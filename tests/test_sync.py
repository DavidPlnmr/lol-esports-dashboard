from datetime import UTC, datetime

from grid_pipeline.config import mask_dsn
from grid_pipeline.sync import SyncOptions, matches, time_window

META = {"tournament_id": "42", "tournament_name": "Worlds - 2026 (Swiss)", "series_id": "7"}


def test_no_filter_matches_everything():
    assert matches(META, SyncOptions())


def test_filters_are_ored():
    assert matches(META, SyncOptions(tournaments=["WORLDS"]))
    assert matches(META, SyncOptions(tournament_ids=["42"]))
    assert matches(META, SyncOptions(series_ids=["7"]))
    assert not matches(META, SyncOptions(tournaments=["msi"], tournament_ids=["1"]))


def test_time_window():
    until = datetime(2026, 1, 31, tzinfo=UTC)
    assert time_window(SyncOptions(days=30, until=until)) == ("2026-01-01T00:00:00Z", "2026-01-31T00:00:00Z")
    since = datetime(2025, 12, 1, tzinfo=UTC)
    assert time_window(SyncOptions(since=since, until=until))[0] == "2025-12-01T00:00:00Z"


def test_mask_dsn_hides_password():
    masked = mask_dsn("postgresql://admin:secret@localhost:5432/app_db")
    assert "secret" not in masked and masked == "postgresql://admin:***@localhost:5432/app_db"


def test_rate_limit_wait_parses_grid_error():
    from grid_pipeline.client import rate_limit_wait

    err = {
        "message": "You have exceeded your rate limit",
        "extensions": {"errorDetail": "ENHANCE_YOUR_CALM", "rateLimitResetsIn": "PT30S"},
    }
    assert rate_limit_wait([err]) == 31
    assert rate_limit_wait([{"message": "other error"}]) is None


def test_unsupported_field_pruning():
    from grid_pipeline.client import unsupported_field_paths
    from grid_pipeline.spec import prune_spec

    err = {
        "message": "Requested field is only available from version 3.50",
        "path": ["seriesState", "games", 0, "valid"],
    }
    paths = unsupported_field_paths([err])
    assert paths == [["games", "valid"]]
    spec = {"id": True, "games": {"valid": True, "finished": True}}
    assert prune_spec(spec, paths) == {"id": True, "games": {"finished": True}}


def test_cli_parser_sync_options():
    from grid_pipeline.cli import _sync_options, build_parser

    args = build_parser().parse_args(
        ["sync", "--tournament", "lck", "--tournament", "lpl", "--tournament-id", "42", "--days", "30", "--offline"]
    )
    opts = _sync_options(args)
    assert opts.tournaments == ["lck", "lpl"] and opts.tournament_ids == ["42"]
    assert opts.days == 30 and opts.offline and opts.max_series is None


def test_cli_rejects_invalid_date():
    import pytest

    from grid_pipeline.cli import build_parser

    with pytest.raises(SystemExit):
        build_parser().parse_args(["tournaments", "--since", "01/02/2026"])


def test_new_fields_are_requested_and_stored():
    from grid_pipeline.spec import GAME_SPEC, STAT_MAP

    assert ("forward_percentage", "forwardPercentage") in STAT_MAP
    teams, players = GAME_SPEC["teams"], GAME_SPEC["teams"]["players"]
    assert teams["forwardPercentage"] and players["forwardPercentage"]


def test_cli_refresh_flag():
    from grid_pipeline.cli import _sync_options, build_parser

    assert _sync_options(build_parser().parse_args(["sync", "--refresh"])).refresh is True
