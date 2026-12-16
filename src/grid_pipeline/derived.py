"""Per-player counters computed from the raw `unitKills` and `objectives` lists."""

from typing import Any

from grid_pipeline.spec import DERIVED_PLAYER_COLS, OBJECTIVE_COUNTERS, UNIT_KILL_COUNTERS


def derive_player_counters(unit_kills: Any, objectives: Any) -> dict[str, float]:
    """Return one total per column of `DERIVED_PLAYER_COLS` (0 when the lists are missing or empty)."""
    out = dict.fromkeys(DERIVED_PLAYER_COLS, 0.0)
    for item in unit_kills if isinstance(unit_kills, list) else []:
        for col, unit in UNIT_KILL_COUNTERS.items():
            if item.get("unitName") == unit:
                out[col] += item.get("count") or 0
    for item in objectives if isinstance(objectives, list) else []:
        for col, prefix in OBJECTIVE_COUNTERS.items():
            if str(item.get("id") or "").startswith(prefix):
                out[col] += item.get("completionCount") or 0
    return out
