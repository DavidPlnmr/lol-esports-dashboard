"""Deterministic fake match data shaped like the dashboard's SQL results (no database needed)."""

import numpy as np
import pandas as pd

PATCHES = ["16.9", "16.10", "16.11"]  # 16.10 must sort after 16.9
CHAMPIONS = ["Ahri", "Jinx", "Lulu", "Xerath", "Viego", "Ornn", "Kaisa", "Thresh", "Zed", "Sejuani", "Gnar", "Leona"]
TEAMS = {f"t{i}": f"Team {i}" for i in range(6)}


def build(n_games: int = 72, seed: int = 7) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    games, teams, players, drafts = [], [], [], []
    team_ids = list(TEAMS)
    for g in range(n_games):
        series_id = f"s{g // 3}"
        blue, red = rng.choice(team_ids, 2, replace=False)
        winner = blue if rng.random() < 0.55 else red
        minutes = float(rng.normal(32, 5))
        started = pd.Timestamp("2026-03-01", tz="UTC") + pd.Timedelta(days=g)
        game_id = f"g{g}"
        games.append(
            {
                "game_id": game_id,
                "series_id": series_id,
                "game_no": g % 3 + 1,
                "game_started_at": started.isoformat(),
                "series_started_at": started.isoformat(),
                "series_format": "best-of-3",
                "tournament_id": "tour1",
                "tournament_name": "LCK - Split 3 2026 (Groups: Legend Group)",
                "duration_s": minutes * 60,
                "patch": PATCHES[g * len(PATCHES) // n_games],
                "blue_team_id": blue,
                "blue_team_name": TEAMS[blue],
                "red_team_id": red,
                "red_team_name": TEAMS[red],
                "winner_team_id": winner,
                "winner_team_name": TEAMS[winner],
            }
        )
        picked = rng.choice(CHAMPIONS, 10, replace=False)  # a champion appears once per game
        for half, (side, team) in enumerate((("blue", blue), ("red", red))):
            won = int(team == winner)
            kills = int(rng.integers(5, 25)) + 4 * won
            objectives = [
                {
                    "id": "slayDragon",
                    "completionCount": int(rng.integers(0, 5)),
                    "completedFirst": bool(rng.random() < 0.5),
                },
                {"id": "slayBaron", "completionCount": int(rng.integers(0, 2)), "completedFirst": False},
                {
                    "id": "destroyTower",
                    "completionCount": int(rng.integers(2, 11)),
                    "completedFirst": bool(rng.random() < 0.5),
                },
                {"id": "slayRiftHerald", "completionCount": int(rng.integers(0, 2)), "completedFirst": False},
                {"id": "slayVoidGrub", "completionCount": int(rng.integers(0, 4)), "completedFirst": False},
            ]
            teams.append(
                {
                    "game_id": game_id,
                    "series_id": series_id,
                    "game_no": g % 3 + 1,
                    "team_id": team,
                    "team": TEAMS[team],
                    "side": side,
                    "won": won,
                    "kills": kills,
                    "deaths": int(rng.integers(5, 25)),
                    "assists": int(rng.integers(10, 50)),
                    "net_worth": 60000 + 8000 * won,
                    "total_money_earned": 60000 + 8000 * won + int(rng.integers(-3000, 3000)),
                    "first_kill": int(rng.random() < 0.5),
                    "structures_destroyed": 8,
                    "damage_dealt": 70000,
                    "damage_taken": 65000,
                    "experience_points": 90000,
                    "vision_score": 200,
                    "forward_percentage": float(rng.uniform(10, 50)),
                    "objectives_json": objectives,
                }
            )
            champs = picked[half * 5 : half * 5 + 5]
            for slot, champion in enumerate(champs):
                players.append(
                    {
                        "game_id": game_id,
                        "series_id": series_id,
                        "game_no": g % 3 + 1,
                        "team_id": team,
                        "team": TEAMS[team],
                        "side": side,
                        "won": won,
                        "player_id": f"{team}-p{slot}",
                        "player": f"{TEAMS[team]} P{slot}",
                        "role": None,
                        "champion_id": champion.lower(),
                        "champion": champion,
                        "duration_s": minutes * 60,
                        "kills": int(rng.integers(0, 10)),
                        "deaths": int(rng.integers(0, 8)),
                        "assists": int(rng.integers(0, 15)),
                        "net_worth": 11000,
                        "total_money_earned": 12000 + 500 * slot,
                        "first_kill": 0,
                        "structures_destroyed": 1,
                        "damage_dealt": 14000 + 1000 * slot,
                        "damage_taken": 13000,
                        "vision_score": int(rng.integers(10, 80)),
                        "forward_percentage": float(rng.uniform(10, 50)),
                        "experience_points": 15000,
                        "unit_kills_json": [{"unitName": "minion", "count": 200}, {"unitName": "ward", "count": 5}],
                        "multikills_json": [],
                        "inventory_json": {"items": []},
                        "wards_destroyed": int(rng.integers(0, 12)),
                        "minion_kills": 200,
                        "neutral_minion_kills": 20,
                        "towers_destroyed": 1,
                        "turret_plates": 1,
                        "scuttle_crabs": 0,
                        "void_grubs": 0,
                        "dragons": 0,
                        "barons": 0,
                        "heralds": 0,
                    }
                )
                drafts.append(
                    {
                        "game_id": game_id,
                        "series_id": series_id,
                        "game_no": g % 3 + 1,
                        "action_no": 6 + slot,
                        "phase": 2,
                        "action": "pick",
                        "team_id": team,
                        "team": TEAMS[team],
                        "side": side,
                        "champion_id": champion.lower(),
                        "champion": champion,
                    }
                )
            for ban in rng.choice(CHAMPIONS, 5, replace=False):
                drafts.append(
                    {
                        "game_id": game_id,
                        "series_id": series_id,
                        "game_no": g % 3 + 1,
                        "action_no": 1,
                        "phase": 1,
                        "action": "ban",
                        "team_id": team,
                        "team": TEAMS[team],
                        "side": side,
                        "champion_id": ban.lower(),
                        "champion": ban,
                    }
                )
    team_meta = pd.DataFrame(
        {
            "short_name": [f"T{i}" for i in range(6)],
            "logo_url": [None] * 6,
            "color": ["#4C9BE8", "#E8574C", "#3DBE8B", "#F2A33A", "#7C6CF6", "#C46FD6"],
        },
        index=pd.Index(team_ids, name="team_id"),
    )
    return {
        "games": pd.DataFrame(games),
        "teams": pd.DataFrame(teams),
        "players": pd.DataFrame(players),
        "drafts": pd.DataFrame(drafts),
        "team_meta": team_meta,
    }
