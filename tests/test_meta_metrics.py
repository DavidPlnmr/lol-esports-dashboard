import numpy as np
import pandas as pd

from lolboard import metrics
from tests import synthetic


def _frames():
    raw = synthetic.build()
    games = metrics.enrich_games(raw["games"])
    teams = metrics.enrich_teams(raw["teams"], games)
    players = metrics.enrich_players(raw["players"], teams, games)
    return games, teams, players, raw["drafts"]


def test_patch_key_sorts_numerically():
    assert metrics.sort_patches(["16.10", "16.9", "15.24", None]) == ["15.24", "16.9", "16.10"]


def test_valid_minutes_drops_data_errors():
    out = metrics.valid_minutes(pd.Series([0.0, 5.0, 33.0, 17335.0]))
    assert out.isna().tolist() == [True, True, False, True]


def test_patch_summary():
    games, teams, _, _ = _frames()
    out = metrics.patch_summary(teams)
    assert out["patch"].tolist() == ["16.9", "16.10", "16.11"] and out["games"].sum() == len(games)
    assert out["blue_wr"].between(0, 100).all() and out["minutes"].between(10, 90).all()


def test_champion_patch_stats_and_presence_change():
    games, _, players, drafts = _frames()
    stats = metrics.champion_patch_stats(players, drafts, games)
    # every game has 10 picks: presence counts each pick once per game, so picks sum to 10 x games
    assert stats["picks"].sum() == 10 * len(games)
    first = stats[stats["patch"] == "16.9"]
    assert first["presence"].between(0, 200).all()
    table = metrics.presence_change(stats, "16.10", "16.9")
    assert {"champion", "presence", "previous", "delta"} <= set(table.columns)
    assert np.allclose(table["delta"], table["presence"] - table["previous"].fillna(0))
    assert metrics.presence_change(stats, "16.9", None)["delta"].isna().all()


def test_objective_impact_rates_are_percentages():
    _, teams, _, _ = _frames()
    out = metrics.objective_impact(teams)
    assert {"First blood", "First tower", "Most gold at the end"} <= set(out["milestone"])
    assert out["winrate"].dropna().between(0, 100).all()
    assert out.set_index("milestone").loc["Most gold at the end", "winrate"] > 50  # synthetic winners earn more gold


def test_game_table_has_one_row_per_game():
    games, teams, _, _ = _frames()
    out = metrics.game_table(games, teams)
    assert len(out) == len(games) and out["total_kills"].notna().all()
    assert out["matchup"].str.contains(" vs ").all()


def test_patch_axis_is_categorical_and_ordered():
    from lolboard import charts

    patches = metrics.sort_patches(["16.11", "16.7", "16.10", "16.9"])
    assert patches == ["16.7", "16.9", "16.10", "16.11"]
    df = pd.DataFrame({"patch": patches, "y": [1.0, 2.0, 3.0, 4.0]})
    fig = charts.line_by_patch(df, "y", "Y", patches)
    assert fig.layout.xaxis.type == "category"  # never parsed as a float
    assert list(fig.layout.xaxis.categoryarray) == patches
    assert list(fig.data[0].x) == patches
