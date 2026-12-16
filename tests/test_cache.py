from grid_pipeline.cache import LocalCache


def test_index_roundtrip_and_state(tmp_path):
    cache = LocalCache(tmp_path / "raw")
    assert cache.read_index() == {}
    index = cache.update_index([{"id": 1, "tournament": {"id": "9", "name": "LCK"}}, {"id": 2, "tournament": None}])
    assert index["1"] == {"tournament_id": "9", "tournament_name": "LCK"}
    assert index["2"] == {"tournament_id": None, "tournament_name": None}
    assert cache.read_index() == index  # persisted on disk

    assert cache.read_state("1") is None
    cache.write_state("1", {"id": "1", "finished": True})
    assert cache.read_state("1") == {"id": "1", "finished": True}


class _FakeClient:
    def __init__(self):
        self.calls = 0

    def query_state(self, query, variables):
        self.calls += 1
        return {"seriesState": {"id": variables["id"], "finished": True}}


def test_finished_state_is_fetched_once(tmp_path):
    cache, client = LocalCache(tmp_path), _FakeClient()
    state, cached = cache.get_or_fetch_state(client, "7", "query", "id")
    assert state["id"] == "7" and cached is False
    state, cached = cache.get_or_fetch_state(client, "7", "query", "id")
    assert cached is True and client.calls == 1


def test_force_redownloads_finished_series(tmp_path):
    cache, client = LocalCache(tmp_path), _FakeClient()
    cache.get_or_fetch_state(client, "7", "query", "id")
    _, cached = cache.get_or_fetch_state(client, "7", "query", "id", force=True)
    assert cached is False and client.calls == 2
