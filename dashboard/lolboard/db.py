"""READ-ONLY PostgreSQL connection and query execution into DataFrames."""

from __future__ import annotations

import pandas as pd
import psycopg
from psycopg.types.numeric import FloatLoader

from grid_pipeline.config import mask_dsn
from lolboard import config

REQUIRED_RELATIONS = ["v_series", "v_games", "v_player_games", "v_draft", "team_games"]


def connect() -> psycopg.Connection:
    """Read-only session: the dashboard cannot modify anything in the database."""
    conn = psycopg.connect(
        config.DSN,
        autocommit=True,
        connect_timeout=5,
        options="-c default_transaction_read_only=on",
    )
    # NUMERIC columns come back as float (not Decimal): simpler for pandas/plotly.
    conn.adapters.register_loader("numeric", FloatLoader)
    return conn


def query(sql: str, params: tuple | dict | None = None) -> pd.DataFrame:
    with connect() as conn:
        cur = conn.execute(sql, params)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def healthcheck() -> tuple[bool, str]:
    """(ok, readable error message)."""
    if not config.DSN:
        return False, "DATABASE_URL variable is missing. Copy `.env.example` to `.env` at the project root."
    try:
        with connect() as conn:
            missing = [
                r
                for r in REQUIRED_RELATIONS
                if conn.execute("SELECT to_regclass(%s)", (f"public.{r}",)).fetchone()[0] is None
            ]
            outdated = not missing and (
                conn.execute(
                    "SELECT 1 FROM information_schema.columns WHERE table_name = 'teams' AND column_name = 'logo_url'"
                ).fetchone()
                is None
            )
    except psycopg.OperationalError as exc:
        return False, (
            f"Cannot connect to PostgreSQL ({mask_dsn(config.DSN)}).\n\n{exc}\n\n"
            "Is the container running?  ->  `docker compose up -d`"
        )
    if outdated:
        return False, (
            "The database schema is outdated (missing team columns). "
            "Run `uv run grid-pipeline report` to migrate it, then `uv run grid-pipeline sync-teams` for the logos."
        )
    if missing:
        return False, (
            "Tables/views not found in the `public` schema: " + ", ".join(missing) + ".\n\n"
            "Run the pipeline to create the schema and load the data, for example:\n"
            "`uv run grid-pipeline sync --tournament <name>`"
        )
    return True, ""
