"""Command-line interface : `grid-pipeline {check,tournaments,sync,report}`."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime

import psycopg

from grid_pipeline import report
from grid_pipeline.client import GridClient, GridError
from grid_pipeline.config import DEFAULT_DSN, LOL_TITLE_ID, PipelineConfig, mask_dsn
from grid_pipeline.introspection import SchemaQueryBuilder
from grid_pipeline.schema import connect_and_migrate
from grid_pipeline.sync import SyncOptions, list_tournaments, run_sync, sync_team_assets


def _date(value: str) -> datetime:
    try:
        return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid date '{value}' (format YYYY-MM-DD)") from None


def cmd_check(cfg: PipelineConfig, _args: argparse.Namespace) -> None:
    client = GridClient(cfg.central_url, cfg.state_url)
    query, var, missing = SchemaQueryBuilder(client, cfg.schema_file, cfg.auto_depth).build_state_query()
    print(f"Generated query ({len(query)} characters), variable ${var}:\n")
    print(query, "\n")
    if missing:
        print("Curated fields MISSING from the schema (skipped):")
        for m in missing:
            print("  -", m)
    else:
        print("All curated fields exist in the schema.")
    if "teams" not in query or "players" not in query:
        print("\nWARNING: teams/players missing from the query -> no per-team/player stats.")


def cmd_tournaments(cfg: PipelineConfig, args: argparse.Namespace) -> None:
    counts = list_tournaments(cfg, _period_options(args))
    if not counts:
        print("No series in this period.")
        return
    print("Available tournaments (import them with `sync --tournament-id ID` or `sync --tournament NAME`):\n")
    for (tid, name), n in sorted(counts.items(), key=lambda kv: kv[0][1] or ""):
        print(f"  {n:>4} series  id={tid}  {name}")


def cmd_sync(cfg: PipelineConfig, args: argparse.Namespace) -> None:
    conn = connect_and_migrate(cfg.dsn)
    print(f"PostgreSQL connection OK: {mask_dsn(cfg.dsn)}")
    opts = _sync_options(args)
    if opts.offline and opts.refresh:
        sys.exit("--offline and --refresh are contradictory: refreshing needs the API.")
    if not (opts.tournaments or opts.tournament_ids or opts.series_ids):
        print("No filter: ALL tournaments in the period will be imported.")
    result = run_sync(conn, cfg, opts)

    if result.unmatched_tournaments:
        print("No series match the filters. Tournaments found:")
        for name, c in result.unmatched_tournaments.most_common():
            print(f"  {c:>4}  {name}")
    else:
        print("\nSummary:", dict(result.totals))
    if result.errors:
        print(f"{len(result.errors)} error(s):")
        for s, msg in result.errors:
            print(f"  {s}: {msg}")
    if not opts.offline:
        _sync_teams(conn, cfg, only_missing=True)
    report.print_summary(conn, mask_dsn(cfg.dsn))


def _sync_teams(conn: psycopg.Connection, cfg: PipelineConfig, only_missing: bool) -> None:
    try:
        n = sync_team_assets(conn, GridClient(cfg.central_url, cfg.state_url), only_missing)
        print(f"Team logos updated: {n}")
    except GridError as exc:  # non-blocking: the stats are already imported
        print(f"Team logos not retrieved: {str(exc)[:200]}")


def cmd_sync_teams(cfg: PipelineConfig, args: argparse.Namespace) -> None:
    conn = connect_and_migrate(cfg.dsn)
    _sync_teams(conn, cfg, only_missing=not args.all)


def cmd_report(cfg: PipelineConfig, _args: argparse.Namespace) -> None:
    report.print_report(connect_and_migrate(cfg.dsn))


def _period_options(args: argparse.Namespace) -> SyncOptions:
    """Period-only options (`tournaments` command)."""
    return SyncOptions(days=args.days, since=args.since, until=args.until)


def _sync_options(args: argparse.Namespace) -> SyncOptions:
    return SyncOptions(
        tournaments=args.tournament or [],
        tournament_ids=args.tournament_id or [],
        series_ids=args.series_id or [],
        days=args.days,
        since=args.since,
        until=args.until,
        max_series=args.max_series,
        sleep=args.sleep,
        offline=args.offline,
        refresh=args.refresh,
    )


def _add_period(p: argparse.ArgumentParser) -> None:
    p.add_argument("--days", type=int, default=120, help="Window in days before --until (default: 120)")
    p.add_argument("--since", type=_date, help="Period start YYYY-MM-DD (takes precedence over --days)")
    p.add_argument("--until", type=_date, help="Period end YYYY-MM-DD (default: now)")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="grid-pipeline", description="GRID Open Access (LoL) -> PostgreSQL pipeline")
    ap.add_argument("--title-id", default=LOL_TITLE_ID, help="GRID game identifier (LoL = 3)")
    ap.add_argument("--dsn", default=DEFAULT_DSN, help="PostgreSQL connection string (default: env DATABASE_URL)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="Generate and print the GraphQL query via introspection").set_defaults(func=cmd_check)

    t = sub.add_parser("tournaments", help="List the tournaments available over a period")
    _add_period(t)
    t.set_defaults(func=cmd_tournaments)

    s = sub.add_parser("sync", help="Import series into the database")
    s.add_argument("--tournament", action="append", metavar="NAME", help="Tournament name substring (repeatable)")
    s.add_argument("--tournament-id", action="append", metavar="ID", help="Exact tournament id (repeatable)")
    s.add_argument("--series-id", action="append", metavar="ID", help="Exact series id (repeatable)")
    _add_period(s)
    s.add_argument("--max-series", type=int, help="Limit the number of series processed")
    s.add_argument("--sleep", type=float, default=0.3, help="Pause (s) between two API calls")
    s.add_argument(
        "--refresh", action="store_true", help="Re-download series even if cached (needed after adding new fields)"
    )
    s.add_argument("--offline", action="store_true", help="Use only the local cache (raw/)")
    s.set_defaults(func=cmd_sync)

    st = sub.add_parser("sync-teams", help="Fetch logo, short name and color of the teams in the database")
    st.add_argument("--all", action="store_true", help="Update all teams (default: those without a logo)")
    st.set_defaults(func=cmd_sync_teams)

    sub.add_parser("report", help="Checks and samples on the database content").set_defaults(func=cmd_report)
    return ap


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    cfg = PipelineConfig(title_id=args.title_id, dsn=args.dsn)
    if args.cmd in ("sync", "sync-teams", "report") and not cfg.dsn:
        sys.exit("Missing DATABASE_URL: copy .env.example to .env and fill it in.")
    try:
        args.func(cfg, args)
    except GridError as exc:
        sys.exit(f"GRID error:\n{exc}")
