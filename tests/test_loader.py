from grid_pipeline.loader import PostgresSeriesLoader, extract_grid_role, iso_seconds, scalar


def test_iso_seconds():
    assert iso_seconds("PT32M10.5S") == 1930.5
    assert iso_seconds("PT1H2M3S") == 3723
    assert iso_seconds(None) is None
    assert iso_seconds("gibberish") is None


def test_scalar():
    assert scalar(True) == 1
    assert scalar({"a": 1}) == '{"a":1}'
    assert scalar(5) == 5


def test_extract_grid_role():
    assert extract_grid_role({"roles": [{"name": "Jungler"}]}) == "jungle"
    assert extract_grid_role({"role": "ADC"}) == "bot"
    assert extract_grid_role({"roles": []}) is None
    assert extract_grid_role({}) is None


def _game(winner: str, seq: int = 1):
    return {"sequenceNumber": seq, "teams": [{"id": "1", "won": winner == "1"}, {"id": "2", "won": winner == "2"}]}


def test_series_winner_needs_majority():
    f = PostgresSeriesLoader._compute_series_winner
    assert f({"format": "best-of-3"}, [_game("1"), _game("2", 2), _game("1", 3)]) == "1"
    assert f({"format": "best-of-5"}, [_game("1"), _game("2", 2)]) is None
    assert f({"format": None}, [_game("1")]) is None


def test_game_usable():
    ok = {"finished": True, "teams": [{}]}
    assert PostgresSeriesLoader._is_game_usable(ok)
    assert not PostgresSeriesLoader._is_game_usable({**ok, "forfeited": True})
    assert not PostgresSeriesLoader._is_game_usable({**ok, "valid": False})
    assert not PostgresSeriesLoader._is_game_usable({"finished": True, "teams": []})
