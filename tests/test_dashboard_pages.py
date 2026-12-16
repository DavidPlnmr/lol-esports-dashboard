"""Run every dashboard page against synthetic data (no database, no network)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from lolboard import assets, db, metrics, queries
from tests import synthetic

APP = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")
PAGES = ["views/series.py", "views/teams.py", "views/players.py", "views/champions.py", "views/meta.py"]


@pytest.fixture
def fake_data(monkeypatch):
    raw = synthetic.build()
    games = metrics.enrich_games(raw["games"])
    teams = metrics.enrich_teams(raw["teams"], games)
    players = metrics.enrich_players(raw["players"], teams, games)
    monkeypatch.setattr(db, "healthcheck", lambda: (True, ""))
    monkeypatch.setattr(assets, "champion_icon", lambda name: None)  # no network
    for name, value in {
        "games": games,
        "team_games": teams,
        "player_games": players,
        "drafts": raw["drafts"],
        "team_meta": raw["team_meta"],
    }.items():
        monkeypatch.setattr(queries, name, lambda value=value: value)
    return raw


@pytest.mark.parametrize("page", PAGES)
def test_page_renders_without_error(fake_data, page):
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.switch_page(page)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error


def test_meta_page_content(fake_data):
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    at.switch_page("views/meta.py")
    at.run()
    assert not at.exception
    assert len(at.tabs) == 4
    patch_table = at.dataframe[0].value
    assert list(patch_table["Patch"]) == ["16.9", "16.10", "16.11"]  # numeric patch order
    assert patch_table["Games"].sum() == 72
