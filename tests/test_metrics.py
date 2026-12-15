import re

import numpy as np
import pandas as pd

from lolboard import metrics


def test_fmt_duration():
    assert metrics.fmt_duration(1930) == "32:10"
    assert metrics.fmt_duration(3723) == "1:02:03"
    assert metrics.fmt_duration(None) == "–"


def test_cs_total_with_and_without_filter():
    units = [{"unitName": "minion", "count": 100}, {"unitName": "dragon", "count": 1}]
    assert metrics.cs_total(units, None) == 101
    assert metrics.cs_total(units, re.compile("minion")) == 100
    assert np.isnan(metrics.cs_total(None, None))


def test_multikills_text():
    assert (
        metrics.multikills_text([{"numberOfKills": 2, "count": 3}, {"numberOfKills": 5, "count": 1}])
        == "Double ×3 · Penta ×1"
    )


def test_series_table_score_and_winner():
    base = {
        "series_started_at": "x",
        "tournament_name": "T",
        "series_format": "best-of-3",
        "blue_team_id": "a",
        "blue_team_name": "A",
        "red_team_id": "b",
        "red_team_name": "B",
        "minutes": 30.0,
        "patch": "16.1",
        "date": pd.Timestamp("2026-01-01", tz="UTC"),
    }
    games = pd.DataFrame(
        [
            {**base, "series_id": "s", "game_no": 1, "winner_team_id": "a"},
            {**base, "series_id": "s", "game_no": 2, "winner_team_id": "a"},
        ]
    )
    row = metrics.series_table(games).iloc[0]
    assert (row["score"], row["winner"], row["games"]) == ("2 – 0", "A", 2)


def test_split_tournament():
    assert metrics.split_tournament("LCK - Split 3 2026 (Groups: Legend Group)") == (
        "LCK - Split 3 2026",
        "Groups: Legend Group",
    )
    assert metrics.split_tournament("MSI") == ("MSI", None)
    assert metrics.split_tournament(None) == (None, None)


def test_champion_stats_pick_ban_winrate():
    players = pd.DataFrame(
        {
            "champion": ["Ahri", "Ahri", "Zed"],
            "game_id": ["g1", "g2", "g1"],
            "won": [1, 0, 1],
            "kills": [4, 2, 1],
            "deaths": [1, 1, 0],
            "assists": [2, 2, 0],
            "player_id": ["p1", "p1", "p2"],
        }
    )
    drafts = pd.DataFrame(
        {"action": ["ban", "ban", "pick"], "champion": ["Zed", "Ahri", "Ahri"], "game_id": ["g1", "g1", "g1"]}
    )
    out = metrics.champion_stats(players, drafts, total_games=2).set_index("champion")
    assert out.loc["Ahri", "picks"] == 2 and out.loc["Ahri", "winrate"] == 50
    assert out.loc["Ahri", "bans"] == 1 and out.loc["Zed", "bans"] == 1
    assert out.loc["Zed", "presence"] == 100  # 1 pick + 1 ban over 2 games


def test_objective_index_parsing():
    idx = metrics._objective_index([{"id": "slayBaron", "completionCount": 2, "completedFirst": True}])
    assert idx == {"slayBaron": (2, True)}
    assert metrics._objective_index(None) == {}


def test_role_helpers_without_config_dependency():
    assert metrics.role_rank("top") == 0 and metrics.role_rank(None) == 99
    assert metrics.role_label("support") == "Support" and metrics.role_label(None) == "–"
