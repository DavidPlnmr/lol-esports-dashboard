"""SQL queries (on the v_* views) and cached loaders. The cache expires after 60 s or via "Refresh".

The volume is modest (a few thousand rows): whole tables are loaded once, then the pages
filter in memory with pandas.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from lolboard import db, metrics

TTL = 60

GAMES_SQL = """
SELECT g.game_id, g.series_id, g.game_no, g.game_started_at, g.series_started_at, g.series_format,
       g.tournament_id, g.tournament_name, g.duration_s, g.patch,
       g.blue_team_id, g.blue_team_name, g.red_team_id, g.red_team_name,
       g.winner_team_id, g.winner_team_name
FROM v_games g
ORDER BY g.series_started_at, g.game_no
"""

TEAMS_SQL = """
SELECT tg.game_id, g.series_id, g.sequence_number AS game_no, tg.team_id, t.name AS team, tg.side, tg.won,
       tg.kills, tg.deaths, tg.assists, tg.net_worth, tg.total_money_earned, tg.first_kill,
       tg.structures_destroyed, tg.damage_dealt, tg.damage_taken, tg.experience_points, tg.vision_score,
       tg.forward_percentage, tg.objectives_json
FROM team_games tg
JOIN games g ON g.game_id = tg.game_id
LEFT JOIN teams t ON t.team_id = tg.team_id
"""

PLAYERS_SQL = """
SELECT game_id, series_id, game_no, team_id, team, side, won, player_id, player, role, champion_id, champion,
       duration_s, kills, deaths, assists, net_worth, total_money_earned, first_kill, structures_destroyed,
       damage_dealt, damage_taken, vision_score, forward_percentage, experience_points,
       unit_kills_json, multikills_json, inventory_json,
       wards_destroyed, minion_kills, neutral_minion_kills, towers_destroyed, turret_plates,
       scuttle_crabs, void_grubs, dragons, barons, heralds
FROM v_player_games
"""

DRAFT_SQL = """
SELECT game_id, series_id, game_no, action_no, phase, action, team_id, team, side, champion_id, champion
FROM v_draft
ORDER BY game_id, action_no
"""

UNIT_DIAG_SQL = """
SELECT u->>'unitName' AS unit, SUM((u->>'count')::numeric) AS total, COUNT(DISTINCT pg.game_id) AS games
FROM player_games pg,
     jsonb_array_elements(CASE WHEN jsonb_typeof(pg.unit_kills_json) = 'array' THEN pg.unit_kills_json ELSE '[]'::jsonb END) u
GROUP BY 1 ORDER BY 2 DESC
"""

ROLE_DIAG_SQL = (
    "SELECT COALESCE(role, '<NULL>') AS role, COUNT(*) AS row_count FROM player_games GROUP BY 1 ORDER BY 2 DESC"
)

OBJ_DIAG_SQL = """
SELECT o->>'id' AS objective, o->>'type' AS type, SUM((o->>'completionCount')::numeric) AS total
FROM team_games tg,
     jsonb_array_elements(CASE WHEN jsonb_typeof(tg.objectives_json) = 'array' THEN tg.objectives_json ELSE '[]'::jsonb END) o
GROUP BY 1, 2 ORDER BY 3 DESC
"""


@st.cache_data(ttl=TTL, show_spinner=False)
def games() -> pd.DataFrame:
    return metrics.enrich_games(db.query(GAMES_SQL))


@st.cache_data(ttl=TTL, show_spinner=False)
def team_games() -> pd.DataFrame:
    """One row per team and game, with objectives, opponent and diffs."""
    return metrics.enrich_teams(db.query(TEAMS_SQL), games())


@st.cache_data(ttl=TTL, show_spinner=False)
def player_games() -> pd.DataFrame:
    """One row per player and game, with derived metrics (KDA, KP, CS...)."""
    return metrics.enrich_players(db.query(PLAYERS_SQL), team_games(), games())


@st.cache_data(ttl=TTL, show_spinner=False)
def team_meta() -> pd.DataFrame:
    """Short name, logo and color per team (index: team_id). Populated by `grid-pipeline sync-teams`."""
    return db.query("SELECT team_id, short_name, logo_url, color FROM teams").set_index("team_id")


def team_logo(team_id: str | None) -> str | None:
    meta = team_meta()
    if team_id is None or team_id not in meta.index:
        return None
    url = meta.at[team_id, "logo_url"]
    return url if isinstance(url, str) and url else None


@st.cache_data(ttl=TTL, show_spinner=False)
def drafts() -> pd.DataFrame:
    return db.query(DRAFT_SQL)


# Per-series accessors (used by the series detail view).
def series_teams(series_id: str) -> pd.DataFrame:
    df = team_games()
    return df[df["series_id"] == series_id]


def series_players(series_id: str) -> pd.DataFrame:
    df = player_games()
    return df[df["series_id"] == series_id]


def series_draft(series_id: str) -> pd.DataFrame:
    df = drafts()
    return df[df["series_id"] == series_id]


@st.cache_data(ttl=TTL, show_spinner=False)
def diagnostics() -> dict[str, pd.DataFrame]:
    return {
        "Units killed (unitName)": db.query(UNIT_DIAG_SQL),
        "Stored roles": db.query(ROLE_DIAG_SQL),
        "Team objectives": db.query(OBJ_DIAG_SQL),
    }
