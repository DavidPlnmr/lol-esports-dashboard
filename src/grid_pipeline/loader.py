import json
import re
from collections import Counter
from typing import Any

import psycopg

from grid_pipeline.derived import derive_player_counters
from grid_pipeline.spec import (
    DERIVED_PLAYER_COLS,
    PLAYER_JSON_MAP,
    ROLE_ALIASES,
    STAT_MAP,
    TEAM_JSON_MAP,
)
from grid_pipeline.utils import iso_seconds  # noqa: F401  (re-exported)


def scalar(v: Any) -> Any:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    return v


def sid(v: Any) -> str | None:
    return None if v is None else str(v)


def extract_grid_role(player: dict[str, Any]) -> str | None:
    """Extract and normalize only the role provided by GRID (`roles` / `role`), without guessing."""
    roles = player.get("roles") or player.get("role")
    if not roles:
        return None

    candidates = roles if isinstance(roles, list) else [roles]
    for item in candidates:
        raw = (item.get("name") or item.get("id")) if isinstance(item, dict) else item
        if raw:
            cleaned = str(raw).strip().lower()
            return ROLE_ALIASES.get(cleaned, cleaned)
    return None


class PostgresSeriesLoader:
    """Load a GRID series into PostgreSQL transactionally and idempotently."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self.team_cols = (
            ["game_id", "team_id", "side", "won"] + [c for c, _ in STAT_MAP] + [c for c, _ in TEAM_JSON_MAP]
        )
        self.player_cols = (
            ["game_id", "team_id", "player_id", "champion_id", "role"]
            + [c for c, _ in STAT_MAP]
            + [c for c, _ in PLAYER_JSON_MAP]
            + DERIVED_PLAYER_COLS
        )
        self.team_placeholders = ",".join("%s::jsonb" if c.endswith("_json") else "%s" for c in self.team_cols)
        self.player_placeholders = ",".join("%s::jsonb" if c.endswith("_json") else "%s" for c in self.player_cols)

    @staticmethod
    def _is_game_usable(g: dict[str, Any]) -> bool:
        return (
            bool(g.get("finished")) and not g.get("forfeited") and g.get("valid") is not False and bool(g.get("teams"))
        )

    @staticmethod
    def _compute_series_winner(state: dict[str, Any], usable_games: list[dict[str, Any]]) -> str | None:
        wins: Counter[str] = Counter()
        for g in usable_games:
            for t in g["teams"]:
                if t.get("won"):
                    t_id = sid(t["id"])
                    if t_id:
                        wins[t_id] += 1
        m = re.search(r"best-of-(\d+)", state.get("format") or "")
        needed = int(m.group(1)) // 2 + 1 if m else None
        return next((t for t, w in wins.items() if needed and w >= needed), None)

    def _upsert_named(
        self, table: str, id_col: str, id_val: str | None, name: str | None, seen: str | None = ""
    ) -> None:
        if not id_val:
            return
        self.conn.execute(
            f"""INSERT INTO {table}({id_col}, name, last_seen) VALUES (%s, %s, %s)
                ON CONFLICT({id_col}) DO UPDATE SET
                  name = CASE WHEN EXCLUDED.last_seen >= COALESCE({table}.last_seen, '')
                              THEN COALESCE(EXCLUDED.name, {table}.name) ELSE {table}.name END,
                  last_seen = GREATEST(EXCLUDED.last_seen, COALESCE({table}.last_seen, ''))""",
            (id_val, name, seen or ""),
        )

    def _upsert_champion(self, champ_id: str | None, name: str | None) -> None:
        if champ_id:
            self.conn.execute(
                """INSERT INTO champions(champion_id, name) VALUES (%s, %s)
                   ON CONFLICT(champion_id) DO UPDATE SET name = COALESCE(EXCLUDED.name, champions.name)""",
                (champ_id, name),
            )

    def load_series(
        self,
        state: dict[str, Any],
        tournament_id: str | None = None,
        tournament_name: str | None = None,
    ) -> Counter[str]:
        stats: Counter[str] = Counter()
        series_id = sid(state["id"])
        usable: list[dict[str, Any]] = []
        seen_seq: set[int] = set()

        for g in state.get("games") or []:
            if not self._is_game_usable(g):
                stats["games_skipped_incomplete"] += 1
                continue
            seq = g.get("sequenceNumber")
            if seq in seen_seq:
                stats["games_duplicate_sequence"] += 1
                continue
            seen_seq.add(seq)
            usable.append(g)

        series_winner = self._compute_series_winner(state, usable)
        series_started = state.get("startedAt")

        with self.conn.transaction():
            self.conn.execute("DELETE FROM series WHERE series_id = %s", (series_id,))

            if tournament_id:
                self.conn.execute(
                    """INSERT INTO tournaments(tournament_id, name) VALUES (%s, %s)
                       ON CONFLICT(tournament_id) DO UPDATE SET
                         name = COALESCE(EXCLUDED.name, tournaments.name)""",
                    (str(tournament_id), tournament_name),
                )

            # Register all teams before `series` (winner_team_id FK)
            for g in usable:
                g_started = g.get("startedAt") or series_started
                for t in g.get("teams") or []:
                    self._upsert_named("teams", "team_id", sid(t["id"]), t.get("name"), g_started)

            self.conn.execute(
                """INSERT INTO series(series_id, tournament_id, format, started_at, winner_team_id)
                   VALUES (%s, %s, %s, %s, %s)""",
                (series_id, sid(tournament_id), state.get("format"), series_started, series_winner),
            )

            for g in usable:
                self._load_game(series_id, g, stats)

            if not stats["games"]:
                self.conn.execute("DELETE FROM series WHERE series_id = %s", (series_id,))

        return stats

    def _load_game(self, series_id: str | None, g: dict[str, Any], stats: Counter[str]) -> None:
        ext = {
            (link.get("dataProvider") or {}).get("name"): (link.get("externalEntity") or {}).get("id")
            for link in (g.get("externalLinks") or [])
        }
        riot_id = ext.get("LOL")
        if riot_id:
            dup = self.conn.execute(
                "SELECT game_id FROM games WHERE riot_game_id = %s AND game_id <> %s",
                (riot_id, g["id"]),
            ).fetchone()
            if dup:
                stats["games_duplicate_riot"] += 1
                return

        side_team = {(t.get("side") or "").lower(): sid(t["id"]) for t in g["teams"]}
        winner = next((sid(t["id"]) for t in g["teams"] if t.get("won")), None)
        started = g.get("startedAt")

        self.conn.execute(
            """INSERT INTO games(game_id, series_id, sequence_number, started_at, duration_s, patch,
                                 blue_team_id, red_team_id, winner_team_id, riot_game_id, live_game_id)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                g["id"],
                series_id,
                g.get("sequenceNumber"),
                started,
                iso_seconds(g.get("duration")),
                (g.get("titleVersion") or {}).get("name"),
                side_team.get("blue"),
                side_team.get("red"),
                winner,
                riot_id,
                ext.get("LOL_LIVE"),
            ),
        )
        stats["games"] += 1

        for t in g["teams"]:
            self._load_team_and_players(g["id"], started, t, stats)

        self._load_draft(g["id"], g.get("draftActions") or [], stats)

    def _load_team_and_players(
        self,
        game_id: str,
        started: str | None,
        t: dict[str, Any],
        stats: Counter[str],
    ) -> None:
        team_id = sid(t["id"])
        t_vals = (
            [game_id, team_id, t.get("side"), scalar(t.get("won"))]
            + [scalar(t.get(gf)) for _, gf in STAT_MAP]
            + [scalar(t.get(gf)) for _, gf in TEAM_JSON_MAP]
        )
        self.conn.execute(
            f"""INSERT INTO team_games({",".join(self.team_cols)}) VALUES ({self.team_placeholders})
                ON CONFLICT(game_id, team_id) DO UPDATE SET
                {", ".join(f"{c} = EXCLUDED.{c}" for c in self.team_cols if c not in ("game_id", "team_id"))}""",
            t_vals,
        )
        stats["team_games"] += 1

        for p in t.get("players") or []:
            player_id = sid(p["id"])
            ch = p.get("character") or {}
            champ_id = sid(ch.get("id"))
            role = extract_grid_role(p)

            self._upsert_named("players", "player_id", player_id, p.get("name"), started)
            self._upsert_champion(champ_id, ch.get("name"))

            p_vals = (
                [game_id, team_id, player_id, champ_id, role]
                + [scalar(p.get(gf)) for _, gf in STAT_MAP]
                + [scalar(p.get(gf)) for _, gf in PLAYER_JSON_MAP]
                + list(derive_player_counters(p.get("unitKills"), p.get("objectives")).values())
            )
            self.conn.execute(
                f"""INSERT INTO player_games({",".join(self.player_cols)}) VALUES ({self.player_placeholders})
                    ON CONFLICT(game_id, player_id) DO UPDATE SET
                    {", ".join(f"{c} = EXCLUDED.{c}" for c in self.player_cols if c not in ("game_id", "player_id"))}""",
                p_vals,
            )
            stats["player_games"] += 1
            if role:
                stats["roles_filled"] += 1
            else:
                stats["roles_missing"] += 1

    def _load_draft(self, game_id: str, raw_actions: list[dict[str, Any]], stats: Counter[str]) -> None:
        phase, previous = 0, None
        actions = sorted(raw_actions, key=lambda a: int(a.get("sequenceNumber") or 0))
        for a in actions:
            if a.get("type") != previous:
                phase += 1
                previous = a.get("type")
            drafter, draftable = a.get("drafter") or {}, a.get("draftable") or {}
            champ_id = sid(draftable.get("id")) if draftable.get("type") in (None, "character") else None
            self._upsert_champion(champ_id, draftable.get("name"))
            self.conn.execute(
                """INSERT INTO draft_actions(game_id, sequence_number, phase, action, team_id, champion_id)
                   VALUES (%s,%s,%s,%s,%s,%s)
                   ON CONFLICT(game_id, sequence_number) DO UPDATE SET
                     phase = EXCLUDED.phase,
                     action = EXCLUDED.action,
                     team_id = EXCLUDED.team_id,
                     champion_id = EXCLUDED.champion_id""",
                (
                    game_id,
                    int(a["sequenceNumber"]),
                    phase,
                    a.get("type"),
                    sid(drafter.get("id")) if drafter.get("type") == "team" else None,
                    champ_id,
                ),
            )
            stats["draft_actions"] += 1
