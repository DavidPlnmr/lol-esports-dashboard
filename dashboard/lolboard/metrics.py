"""Pure transformations (no Streamlit): derived metrics, JSONB column parsing, series table."""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd

from lolboard import config

# Roles are not provided by GRID Open Access (the columns stay empty); kept so the UI works if they appear.
ROLE_ORDER = ["top", "jungle", "mid", "bot", "support"]
ROLE_LABELS = {"top": "Top", "jungle": "Jungle", "mid": "Mid", "bot": "Bot", "support": "Support"}

MULTIKILL_NAMES = {2: "Double", 3: "Triple", 4: "Quadra", 5: "Penta"}

# Columns derived from team objectives: column name -> GRID objective id.
OBJECTIVE_IDS = {
    "dragons": "slayDragon",
    "barons": "slayBaron",
    "heralds": "slayRiftHerald",
    "grubs": "slayVoidGrub",
    "towers": "destroyTower",
}


# --------------------------------------------------------------------------- #
# Formatting
# --------------------------------------------------------------------------- #
def to_local(series: pd.Series) -> pd.Series:
    """ISO UTC text -> datetime in the display time zone."""
    return pd.to_datetime(series, utc=True, errors="coerce").dt.tz_convert(config.TZ)


def fmt_duration(seconds) -> str:
    if seconds is None or pd.isna(seconds):
        return "–"
    s = int(round(float(seconds)))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def result_label(won: pd.Series) -> pd.Series:
    """1/0 -> "Win" / "Loss"."""
    return won.map({1: "Win", 0: "Loss"})


def fmt_int(value) -> str:
    return "–" if value is None or pd.isna(value) else f"{value:,.0f}".replace(",", "\u202f")


def role_label(role) -> str:
    if role is None or (isinstance(role, float) and np.isnan(role)):
        return "–"
    return ROLE_LABELS.get(str(role).lower(), str(role))


def role_rank(role) -> int:
    r = str(role).lower() if role is not None else ""
    return ROLE_ORDER.index(r) if r in ROLE_ORDER else 99


# --------------------------------------------------------------------------- #
# JSONB columns (psycopg already returns them as Python objects; text is tolerated too)
# --------------------------------------------------------------------------- #
def _json(value):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def cs_total(units, pattern: re.Pattern | None) -> float:
    items = _json(units)
    if isinstance(items, dict):
        items = [items]
    total, seen = 0.0, False
    for u in items or []:
        if not isinstance(u, dict):
            continue
        name = str(u.get("unitName") or u.get("id") or "")
        if pattern and not pattern.search(name):
            continue
        count = u.get("count")
        if isinstance(count, (int, float)):
            total += count
            seen = True
    return total if seen else np.nan


def final_items(inventory) -> str:
    """Final build: equipped items (excluding stash)."""
    inv = _json(inventory)
    items = inv.get("items") if isinstance(inv, dict) else inv
    names = []
    for it in items or []:
        if not isinstance(it, dict) or it.get("equipped") is False or it.get("stashed") is True:
            continue
        label = str(it.get("name") or it.get("id") or "?")
        q = it.get("quantity")
        names.append(f"{label} ×{int(q)}" if isinstance(q, (int, float)) and q > 1 else label)
    return ", ".join(names)


def multikills_text(multikills) -> str:
    items = _json(multikills)
    if isinstance(items, dict):
        items = [items]
    parts = []
    for it in sorted((i for i in items or [] if isinstance(i, dict)), key=lambda i: i.get("numberOfKills") or 0):
        n, c = it.get("numberOfKills"), it.get("count")
        if isinstance(c, (int, float)) and c > 0:
            parts.append(f"{MULTIKILL_NAMES.get(n, f'{n}-kills')} ×{int(c)}")
    return " · ".join(parts)


def objectives_table(team_rows: pd.DataFrame) -> pd.DataFrame:
    """One row per team, one column per objective (count, ★ if taken first)."""
    rows = []
    for _, r in team_rows.iterrows():
        items = _json(r.get("objectives_json"))
        if isinstance(items, dict):
            items = [items]
        row = {"Team": r["team"]}
        for it in items or []:
            if not isinstance(it, dict):
                continue
            key = str(it.get("id") or it.get("type") or "?")
            count = it.get("completionCount")
            star = " ★" if it.get("completedFirst") else ""
            row[key] = f"{int(count) if isinstance(count, (int, float)) else '?'}{star}"
        rows.append(row)
    return pd.DataFrame(rows).fillna("0") if rows else pd.DataFrame()


# --------------------------------------------------------------------------- #
# Enriching the raw tables
# --------------------------------------------------------------------------- #
_GAME_COLS = [
    "game_id",
    "date",
    "game_date",
    "tournament_name",
    "competition",
    "patch",
    "minutes",
    "blue_team_name",
    "red_team_name",
]


def split_tournament(name: str | None) -> tuple[str | None, str | None]:
    """« LCK - Split 3 2026 (Groups: Legend Group) » -> (« LCK - Split 3 2026 », « Groups: Legend Group »)."""
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", name or "")
    return (m.group(1), m.group(2)) if m else (name, None)


def enrich_games(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["date"] = to_local(df["series_started_at"])
    df["game_date"] = to_local(df["game_started_at"])
    df["minutes"] = df["duration_s"] / 60.0
    parts = df["tournament_name"].map(split_tournament)
    df["competition"] = parts.map(lambda p: p[0])
    df["stage"] = parts.map(lambda p: p[1])
    return df


def _objective_index(objectives) -> dict[str, tuple[float, bool]]:
    items = _json(objectives)
    if isinstance(items, dict):
        items = [items]
    return {
        str(it.get("id")): (it.get("completionCount") or 0, bool(it.get("completedFirst")))
        for it in items or []
        if isinstance(it, dict)
    }


def enrich_teams(teams: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Adds to each team-game row: objectives, game info, opponent and diffs."""
    df = teams.copy()
    idx = df["objectives_json"].map(_objective_index)
    for col, key in OBJECTIVE_IDS.items():
        df[col] = idx.map(lambda d, k=key: d.get(k, (0, False))[0])
    df["first_tower"] = idx.map(lambda d: float(d.get("destroyTower", (0, False))[1]))
    df["first_dragon"] = idx.map(lambda d: float(d.get("slayDragon", (0, False))[1]))
    df = df.merge(games[_GAME_COLS], on="game_id", how="left")
    df["gpm"] = df["total_money_earned"] / df["minutes"]

    opp = df[["game_id", "team_id", "team", "kills", "total_money_earned", "damage_dealt"]].rename(
        columns={
            "team_id": "opp_id",
            "team": "opponent",
            "kills": "opp_kills",
            "total_money_earned": "opp_gold",
            "damage_dealt": "opp_damage",
        }
    )
    df = df.merge(opp, on="game_id", how="left")
    df = df[df["opp_id"].isna() | (df["team_id"] != df["opp_id"])].copy()
    df["gold_diff"] = df["total_money_earned"] - df["opp_gold"]
    return df.sort_values(["game_date", "game_id"]).reset_index(drop=True)


def enrich_players(players: pd.DataFrame, teams: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Adds derived metrics (KDA, KP, damage/min, CS...) to player-game rows."""
    if players.empty:
        return players
    totals = teams[["game_id", "team_id", "kills", "damage_dealt", "total_money_earned"]].rename(
        columns={"kills": "team_kills", "damage_dealt": "team_damage", "total_money_earned": "team_gold"}
    )
    df = players.merge(totals, on=["game_id", "team_id"], how="left").merge(games[_GAME_COLS], on="game_id", how="left")
    df["opponent"] = np.where(df["side"] == "blue", df["red_team_name"], df["blue_team_name"])

    pattern = re.compile(config.CS_UNIT_REGEX, re.I) if config.CS_UNIT_REGEX else None
    df["kda"] = (df["kills"] + df["assists"]) / df["deaths"].clip(lower=1)
    df["kp"] = (df["kills"] + df["assists"]) / df["team_kills"].replace(0, np.nan) * 100
    df["dpm"] = df["damage_dealt"] / df["minutes"]
    df["gpm"] = df["total_money_earned"] / df["minutes"]
    df["vspm"] = df["vision_score"] / df["minutes"]
    df["wards_pm"] = df["wards_destroyed"] / df["minutes"]
    df["dmg_share"] = df["damage_dealt"] / df["team_damage"].replace(0, np.nan) * 100
    df["cs"] = df["unit_kills_json"].map(lambda u: cs_total(u, pattern))
    df["cs_pm"] = df["cs"] / df["minutes"]
    df["items"] = df["inventory_json"].map(final_items)
    df["multikills"] = df["multikills_json"].map(multikills_text)
    df["role_rank"] = df["role"].map(role_rank)
    df["role_txt"] = df["role"].map(role_label)
    return df.sort_values(["game_date", "game_id", "side", "role_rank", "player"]).reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Aggregated summaries
# --------------------------------------------------------------------------- #
def _mode(s: pd.Series):
    m = s.dropna().mode()
    return m.iat[0] if len(m) else None


def player_summary(df: pd.DataFrame, by: str = "player_id") -> pd.DataFrame:
    """Cumulative stats per player (or per `by`, e.g. "champion") across all provided games."""
    if df.empty:
        return pd.DataFrame()
    df = df.assign(minutes_cs=df["minutes"].where(df["cs"].notna()))
    out = (
        df.sort_values(["game_date", "game_id"])
        .groupby(by)
        .agg(
            player=("player", "last"),
            team=("team", "last"),
            team_id=("team_id", "last"),
            role=("role", _mode),
            games=("game_id", "nunique"),
            wins=("won", "sum"),
            kills=("kills", "sum"),
            deaths=("deaths", "sum"),
            assists=("assists", "sum"),
            damage=("damage_dealt", "sum"),
            gold=("total_money_earned", "sum"),
            vision=("vision_score", "sum"),
            wards=("wards_destroyed", "sum"),
            forward=("forward_percentage", "mean"),
            minutes=("minutes", "sum"),
            team_kills=("team_kills", "sum"),
            dmg_share=("dmg_share", "mean"),
            cs=("cs", lambda s: s.sum(min_count=1)),
            minutes_cs=("minutes_cs", "sum"),
            n_champions=("champion", "nunique"),
            champions=("champion", lambda s: ", ".join(dict.fromkeys(x for x in s if isinstance(x, str) and x))),
        )
        .reset_index()
    )
    out["winrate"] = out["wins"] / out["games"] * 100
    out["kda"] = (out["kills"] + out["assists"]) / out["deaths"].clip(lower=1)
    out["kp"] = (out["kills"] + out["assists"]) / out["team_kills"].replace(0, np.nan) * 100
    out["dpm"] = out["damage"] / out["minutes"]
    out["gpm"] = out["gold"] / out["minutes"]
    out["vspm"] = out["vision"] / out["minutes"]
    out["wards_pm"] = out["wards"] / out["minutes"]
    out["cs_pm"] = out["cs"] / out["minutes_cs"].replace(0, np.nan)
    out["role_rank"] = out["role"].map(role_rank)
    out["role_txt"] = out["role"].map(role_label)
    return out.sort_values(["team", "role_rank", "player"]).reset_index(drop=True)


def series_record(series: pd.DataFrame) -> pd.DataFrame:
    """Series record per team: team_id, series, series_wins."""
    rows = []
    for r in series.itertuples():
        rows.append((r.team_a_id, r.score_a > r.score_b))
        rows.append((r.team_b_id, r.score_b > r.score_a))
    if not rows:
        return pd.DataFrame(columns=["team_id", "series", "series_wins"])
    df = pd.DataFrame(rows, columns=["team_id", "won"])
    return df.groupby("team_id").agg(series=("won", "size"), series_wins=("won", "sum")).reset_index()


def team_summary(tg: pd.DataFrame, series: pd.DataFrame) -> pd.DataFrame:
    """One row per team: records, win rate by side, per-game averages, objectives."""
    if tg.empty:
        return pd.DataFrame()
    out = (
        tg.groupby("team_id")
        .agg(
            team=("team", "last"),
            games=("game_id", "nunique"),
            wins=("won", "sum"),
            minutes=("minutes", "mean"),
            kills=("kills", "mean"),
            deaths=("deaths", "mean"),
            gold_diff=("gold_diff", "mean"),
            gpm=("gpm", "mean"),
            damage=("damage_dealt", "mean"),
            vision=("vision_score", "mean"),
            dragons=("dragons", "mean"),
            barons=("barons", "mean"),
            heralds=("heralds", "mean"),
            grubs=("grubs", "mean"),
            towers=("towers", "mean"),
            first_blood=("first_kill", "mean"),
            first_tower=("first_tower", "mean"),
            first_dragon=("first_dragon", "mean"),
            forward=("forward_percentage", "mean"),
        )
        .reset_index()
    )
    out["winrate"] = out["wins"] / out["games"] * 100
    for side in ("blue", "red"):
        wr = tg[tg["side"] == side].groupby("team_id")["won"].mean() * 100
        out[f"{side}_wr"] = out["team_id"].map(wr)
    for c in ("first_blood", "first_tower", "first_dragon"):
        out[c] = out[c] * 100
    out = out.merge(series_record(series), on="team_id", how="left")
    out[["series", "series_wins"]] = out[["series", "series_wins"]].fillna(0).astype(int)
    return out.sort_values(["winrate", "games"], ascending=False).reset_index(drop=True)


def champion_stats(players: pd.DataFrame, drafts: pd.DataFrame, total_games: int) -> pd.DataFrame:
    """Picks, bans, presence and win rate per champion."""
    if players.empty:
        return pd.DataFrame()
    picks = players.groupby("champion").agg(
        picks=("game_id", "nunique"),
        wins=("won", "sum"),
        kills=("kills", "sum"),
        deaths=("deaths", "sum"),
        assists=("assists", "sum"),
        players=("player_id", "nunique"),
    )
    picks["kda"] = (picks["kills"] + picks["assists"]) / picks["deaths"].clip(lower=1)
    bans = drafts[drafts["action"] == "ban"].groupby("champion")["game_id"].nunique().rename("bans")
    out = picks.join(bans, how="outer").fillna({"picks": 0, "wins": 0, "bans": 0, "players": 0}).reset_index()
    out["presence"] = (out["picks"] + out["bans"]) / max(total_games, 1) * 100
    out["pick_rate"] = out["picks"] / max(total_games, 1) * 100
    out["ban_rate"] = out["bans"] / max(total_games, 1) * 100
    out["winrate"] = (out["wins"] / out["picks"].replace(0, np.nan)) * 100
    return out.sort_values(["presence", "picks"], ascending=False).reset_index(drop=True)


def percentile(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Percentile rank (0-100) of each row on each column: allows comparing different units."""
    return df[cols].rank(pct=True) * 100


# --------------------------------------------------------------------------- #
# Series
# --------------------------------------------------------------------------- #
def series_table(games: pd.DataFrame) -> pd.DataFrame:
    """One row per series: teams, score, format, duration, patch(es)."""
    cols = [
        "series_id",
        "date",
        "tournament",
        "team_a_id",
        "team_a",
        "score_a",
        "score_b",
        "team_b_id",
        "team_b",
        "format",
        "games",
        "minutes",
        "patches",
        "winner",
    ]
    rows = []
    for sid, g in games.sort_values(["series_id", "game_no"]).groupby("series_id", sort=False):
        first = g.iloc[0]
        a_id, b_id = first["blue_team_id"], first["red_team_id"]
        names = {first["blue_team_id"]: first["blue_team_name"], first["red_team_id"]: first["red_team_name"]}
        wins = g["winner_team_id"].value_counts()
        sa, sb = int(wins.get(a_id, 0)), int(wins.get(b_id, 0))
        rows.append(
            {
                "series_id": sid,
                "date": first["date"],
                "tournament": first["tournament_name"],
                "team_a_id": a_id,
                "team_a": names.get(a_id),
                "score_a": sa,
                "score_b": sb,
                "team_b_id": b_id,
                "team_b": names.get(b_id),
                "format": first["series_format"],
                "games": len(g),
                "minutes": g["minutes"].sum(),
                "patches": ", ".join(sorted(g["patch"].dropna().unique())),
                "winner": names.get(a_id) if sa > sb else (names.get(b_id) if sb > sa else None),
            }
        )
    out = pd.DataFrame(rows, columns=cols)
    out["score"] = out["score_a"].astype(str) + " – " + out["score_b"].astype(str)
    return out.sort_values("date", ascending=False, na_position="last").reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Meta: trends by patch
# --------------------------------------------------------------------------- #
MIN_GAME_MINUTES, MAX_GAME_MINUTES = 10, 90  # outside this range the duration is treated as a data error


def patch_key(patch: str | None) -> tuple[int, ...]:
    """'16.10' -> (16, 10), so patches sort numerically ('16.10' after '16.9')."""
    parts = re.findall(r"\d+", patch or "")
    return tuple(int(p) for p in parts) if parts else (-1,)


def sort_patches(patches) -> list[str]:
    return sorted({p for p in patches if isinstance(p, str)}, key=patch_key)


def valid_minutes(minutes: pd.Series) -> pd.Series:
    """Durations in minutes, with implausible values (data errors) replaced by NaN."""
    return minutes.where(minutes.between(MIN_GAME_MINUTES, MAX_GAME_MINUTES))


def patch_summary(tg: pd.DataFrame) -> pd.DataFrame:
    """One row per patch: games, average duration, blue-side win rate, kills and objectives per game."""
    if tg.empty:
        return pd.DataFrame()
    per_game = tg.groupby("game_id").agg(
        patch=("patch", "first"),
        minutes=("minutes", "first"),
        kills=("kills", "sum"),
        dragons=("dragons", "sum"),
        barons=("barons", "sum"),
        heralds=("heralds", "sum"),
        grubs=("grubs", "sum"),
        towers=("towers", "sum"),
    )
    per_game["minutes"] = valid_minutes(per_game["minutes"])
    per_game["kills_pm"] = per_game["kills"] / per_game["minutes"]
    per_game["blue_win"] = tg[tg["side"] == "blue"].set_index("game_id")["won"]
    out = (
        per_game.dropna(subset=["patch"])
        .groupby("patch")
        .agg(
            games=("kills", "size"),
            minutes=("minutes", "mean"),
            blue_wr=("blue_win", "mean"),
            kills=("kills", "mean"),
            kills_pm=("kills_pm", "mean"),
            dragons=("dragons", "mean"),
            barons=("barons", "mean"),
            heralds=("heralds", "mean"),
            grubs=("grubs", "mean"),
            towers=("towers", "mean"),
        )
        .reset_index()
    )
    out["blue_wr"] = out["blue_wr"] * 100
    return out.sort_values("patch", key=lambda s: s.map(patch_key)).reset_index(drop=True)


def champion_patch_stats(players: pd.DataFrame, drafts: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Picks, bans, presence and win rate for every (patch, champion)."""
    if players.empty:
        return pd.DataFrame()
    games_per_patch = games.groupby("patch").size()
    picks = players.groupby(["patch", "champion"]).agg(picks=("game_id", "nunique"), wins=("won", "sum"))
    d = drafts.merge(games[["game_id", "patch"]], on="game_id")
    bans = d[d["action"] == "ban"].dropna(subset=["champion"]).groupby(["patch", "champion"])["game_id"].nunique()
    out = picks.join(bans.rename("bans"), how="outer").fillna(0).reset_index()
    total = out["patch"].map(games_per_patch)
    out["presence"] = (out["picks"] + out["bans"]) / total * 100
    out["pick_rate"] = out["picks"] / total * 100
    out["ban_rate"] = out["bans"] / total * 100
    out["winrate"] = out["wins"] / out["picks"].replace(0, np.nan) * 100
    return out


def presence_change(stats: pd.DataFrame, patch: str, previous: str | None) -> pd.DataFrame:
    """Champion table for `patch` with its presence change (in points) versus `previous`."""
    cur = stats[stats["patch"] == patch].drop(columns="patch")
    if previous is None:
        return cur.assign(previous=np.nan, delta=np.nan).sort_values("presence", ascending=False)
    prev = stats[stats["patch"] == previous].set_index("champion")["presence"].rename("previous")
    out = cur.merge(prev, on="champion", how="left")
    out["delta"] = out["presence"] - out["previous"].fillna(0)
    return out.sort_values("presence", ascending=False).reset_index(drop=True)


def objective_impact(tg: pd.DataFrame) -> pd.DataFrame:
    """Win rate of a team when it achieves a milestone, versus when it does not."""
    if tg.empty:
        return pd.DataFrame()
    milestones = {
        "First blood": tg["first_kill"] == 1,
        "First tower": tg["first_tower"] == 1,
        "First dragon": tg["first_dragon"] == 1,
        "At least one baron": tg["barons"] > 0,
        "3+ dragons": tg["dragons"] >= 3,
        "More kills than the opponent": tg["kills"] > tg["opp_kills"],
        "Most gold at the end": tg["gold_diff"] > 0,
    }
    rows = []
    for label, achieved in milestones.items():
        valid = achieved.notna()
        done, not_done = tg[valid & achieved], tg[valid & ~achieved]
        rows.append(
            {
                "milestone": label,
                "games": len(done),
                "winrate": done["won"].mean() * 100 if len(done) else np.nan,
                "winrate_otherwise": not_done["won"].mean() * 100 if len(not_done) else np.nan,
            }
        )
    return pd.DataFrame(rows)


def game_table(games: pd.DataFrame, tg: pd.DataFrame) -> pd.DataFrame:
    """One row per game with total kills and final gold gap, used for records and rankings."""
    agg = tg.groupby("game_id").agg(
        total_kills=("kills", "sum"),
        gold_gap=("gold_diff", lambda s: s.abs().max()),
    )
    out = games.merge(agg, on="game_id", how="left")
    out["minutes"] = valid_minutes(out["minutes"])
    out["matchup"] = out["blue_team_name"].fillna("?") + " vs " + out["red_team_name"].fillna("?")
    return out
