"""Import orchestration: series selection, fetching (API + cache), database loading."""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg

from grid_pipeline.cache import LocalCache
from grid_pipeline.client import GridClient, GridError, unsupported_field_paths
from grid_pipeline.config import PipelineConfig
from grid_pipeline.introspection import SchemaQueryBuilder
from grid_pipeline.loader import PostgresSeriesLoader
from grid_pipeline.spec import STATE_SPEC, prune_spec

ISO_FMT = "%Y-%m-%dT%H:%M:%SZ"


@dataclass
class SyncOptions:
    tournaments: list[str] = field(default_factory=list)  # substrings (case-insensitive)
    tournament_ids: list[str] = field(default_factory=list)
    series_ids: list[str] = field(default_factory=list)
    days: int = 120
    since: datetime | None = None
    until: datetime | None = None
    max_series: int | None = None
    sleep: float = 0.3
    offline: bool = False
    refresh: bool = False  # re-download finished series even if cached (e.g. after adding fields)


@dataclass
class SyncResult:
    totals: Counter[str] = field(default_factory=Counter)
    errors: list[tuple[str, str]] = field(default_factory=list)
    unmatched_tournaments: Counter[str | None] = field(default_factory=Counter)


def matches(meta: dict[str, Any], opts: SyncOptions) -> bool:
    """A series is kept if it satisfies at least one criterion; no criteria = keep everything."""
    if not (opts.tournaments or opts.tournament_ids or opts.series_ids):
        return True
    name = (meta.get("tournament_name") or "").lower()
    return (
        any(t.lower() in name for t in opts.tournaments)
        or str(meta.get("tournament_id")) in opts.tournament_ids
        or str(meta.get("series_id")) in opts.series_ids
    )


def time_window(opts: SyncOptions, now: datetime | None = None) -> tuple[str, str]:
    until = opts.until or now or datetime.now(UTC)
    since = opts.since or (until - timedelta(days=opts.days))
    return since.strftime(ISO_FMT), until.strftime(ISO_FMT)


def list_tournaments(cfg: PipelineConfig, opts: SyncOptions) -> Counter[tuple[str | None, str | None]]:
    """Tournaments available over the period, with their series count: (id, name) -> count."""
    client = GridClient(cfg.central_url, cfg.state_url)
    since, until = time_window(opts)
    nodes = client.list_series(since, until, cfg.title_id)
    return Counter(((n.get("tournament") or {}).get("id"), (n.get("tournament") or {}).get("name")) for n in nodes)


def _select_online(
    client: GridClient, cache: LocalCache, cfg: PipelineConfig, opts: SyncOptions, result: SyncResult
) -> dict[str, dict[str, Any]]:
    since, until = time_window(opts)
    print(f"[1/3] LoL series from {since} to {until} ...")
    nodes = client.list_series(since, until, cfg.title_id)
    index = cache.update_index(nodes)
    selected = {
        str(n["id"]): {**index[str(n["id"])], "series_id": str(n["id"])}
        for n in nodes
        if matches({**index[str(n["id"])], "series_id": str(n["id"])}, opts)
    }
    if not selected:
        result.unmatched_tournaments.update((n.get("tournament") or {}).get("name") for n in nodes)
    return selected


def _select_offline(cache: LocalCache, opts: SyncOptions) -> dict[str, dict[str, Any]]:
    return {
        sid: {**meta, "series_id": sid}
        for sid, meta in cache.read_index().items()
        if matches({**meta, "series_id": sid}, opts)
    }


def fetch_state_tolerant(
    cache: LocalCache,
    client: GridClient,
    builder: SchemaQueryBuilder,
    series_id: str,
    query: str,
    var: str,
    force: bool = False,
) -> tuple[dict[str, Any] | None, bool]:
    """Fetch a series state; if the API rejects fields (older series), drop them and retry."""
    spec = STATE_SPEC
    for _ in range(5):
        try:
            return cache.get_or_fetch_state(client, series_id, query, var, force)
        except GridError as exc:
            paths = unsupported_field_paths(exc.errors)
            if not paths:
                raise
            spec = prune_spec(spec, paths)
            print(f"      fields not available for this series, skipped: {', '.join('.'.join(p) for p in paths)}")
            query, var, _ = builder.build_state_query(spec)
    raise GridError(f"Series {series_id}: too many unsupported fields.")


def run_sync(conn: psycopg.Connection, cfg: PipelineConfig, opts: SyncOptions) -> SyncResult:
    result = SyncResult()
    cache = LocalCache(cfg.raw_dir)
    loader = PostgresSeriesLoader(conn)

    client: GridClient | None = None
    builder: SchemaQueryBuilder | None = None
    query = var = None

    if opts.offline:
        if not cache.index_file.exists():
            raise GridError(f"No index {cache.index_file}: run an online sync first.")
        selected = _select_offline(cache, opts)
    else:
        client = GridClient(cfg.central_url, cfg.state_url)
        selected = _select_online(client, cache, cfg, opts, result)
        if not selected:
            return result
        print("[2/3] Series State query (introspection) ...")
        builder = SchemaQueryBuilder(client, cfg.schema_file, cfg.auto_depth)
        query, var, missing = builder.build_state_query()
        if missing:
            print("      fields skipped (missing from schema): " + ", ".join(missing))

    ids = list(selected)[: opts.max_series] if opts.max_series else list(selected)
    print(f"[3/3] {len(ids)} series to process ({'offline' if opts.offline else 'API + cache'}) ...")

    for i, series_id in enumerate(ids, 1):
        prefix = f"  [{i}/{len(ids)}] {series_id}"
        try:
            if client is None:
                state, cached = cache.read_state(series_id), True
            else:
                state, cached = fetch_state_tolerant(cache, client, builder, series_id, query, var, opts.refresh)
        except GridError as exc:
            result.errors.append((series_id, str(exc)[:200]))
            print(f"{prefix} ERROR")
            continue

        if not state:
            result.errors.append((series_id, "no data"))
            print(f"{prefix} no data")
            continue
        if not state.get("finished"):
            result.totals["series_skipped_unfinished"] += 1
            print(f"{prefix} not finished, skipped")
            continue

        state.setdefault("id", series_id)
        meta = selected[series_id]
        stats = loader.load_series(state, meta.get("tournament_id"), meta.get("tournament_name"))
        result.totals.update(stats)
        result.totals["series" if stats["games"] else "series_without_usable_game"] += 1
        print(f"{prefix} OK{' (cache)' if cached else ''}  {dict(stats)}")
        if not cached:
            time.sleep(opts.sleep)
    return result


def sync_team_assets(conn: psycopg.Connection, client: GridClient, only_missing: bool = True) -> int:
    """Fill in short name, logo and color of the teams in the database. Return the number of teams updated."""
    where = "WHERE logo_url IS NULL" if only_missing else ""
    ids = [r[0] for r in conn.execute(f"SELECT team_id FROM teams {where} ORDER BY team_id")]
    if not ids:
        return 0
    assets = client.get_team_assets(ids)
    with conn.transaction():
        for tid, a in assets.items():
            conn.execute(
                "UPDATE teams SET short_name = %s, logo_url = %s, color = %s WHERE team_id = %s",
                (a.get("nameShortened"), a.get("logoUrl"), a.get("colorPrimary"), tid),
            )
    conn.commit()  # the initial read opened an implicit transaction: the block above was only a savepoint
    return len(assets)
