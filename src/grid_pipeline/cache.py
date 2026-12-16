import json
from pathlib import Path
from typing import Any

from grid_pipeline.client import GridClient


class LocalCache:
    """Disk cache (`raw/`): series index by tournament and raw JSON states of finished series."""

    def __init__(self, raw_dir: Path):
        self.raw_dir = raw_dir
        self.state_dir = raw_dir / "states"
        self.index_file = raw_dir / "series_index.json"

    def read_index(self) -> dict[str, dict[str, Any]]:
        if not self.index_file.exists():
            return {}
        return json.loads(self.index_file.read_text())

    def update_index(self, nodes: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        index = self.read_index()
        for n in nodes:
            t = n.get("tournament") or {}
            index[str(n["id"])] = {
                "tournament_id": t.get("id"),
                "tournament_name": t.get("name"),
            }
        self.index_file.write_text(json.dumps(index, indent=1, ensure_ascii=False))
        return index

    def read_state(self, series_id: str) -> dict[str, Any] | None:
        path = self.state_dir / f"{series_id}.json"
        return json.loads(path.read_text()) if path.exists() else None

    def write_state(self, series_id: str, state: dict[str, Any]) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        path = self.state_dir / f"{series_id}.json"
        path.write_text(json.dumps(state, indent=1, ensure_ascii=False))

    def get_or_fetch_state(
        self,
        client: GridClient,
        series_id: str,
        query: str,
        var_name: str,
        force: bool = False,
    ) -> tuple[dict[str, Any] | None, bool]:
        """Return (state, from_cache). `force` re-downloads a finished series even if it is cached."""
        cached = self.read_state(series_id)
        if cached and cached.get("finished") and not force:
            return cached, True

        data = client.query_state(query, {var_name: series_id})
        state = data.get("seriesState")
        if state is not None:
            self.write_state(series_id, state)
        return state, False
