# Lol Esports Dashboard

Import professional **League of Legends** series from the **GRID Open Access** API into PostgreSQL, then explore them in a **Streamlit** dashboard (series, teams, players, champions).

```
GRID API ──► local JSON cache (raw/) ──► PostgreSQL ──► Streamlit dashboard (read-only)
          grid-pipeline sync
```

## Requirements

- [uv](https://docs.astral.sh/uv/) (installs Python 3.13 and dependencies)
- Docker with Compose (local PostgreSQL and pgAdmin)
- A GRID Open Access API key

## Setup

```bash
cp .env.example .env    # set GRID_API_KEY and the passwords
make install            # uv sync --group dev
make up                 # PostgreSQL on :5432, pgAdmin on :5050
```

The database schema is created and migrated automatically by the pipeline commands.

## Usage

### Import series

```bash
uv run grid-pipeline tournaments --days 365          # list available tournaments and their ids
uv run grid-pipeline sync --tournament-id 830398     # import by tournament id (repeatable)
uv run grid-pipeline sync --tournament worlds        # or by name substring (repeatable)
uv run grid-pipeline sync --series-id 3012942        # or a single series
uv run grid-pipeline sync --tournament lck --since 2026-01-01 --until 2026-04-01
```

| Option | Effect |
|---|---|
| `--tournament NAME`, `--tournament-id ID`, `--series-id ID` | selectors, combined with OR; with none, **everything in the period is imported** |
| `--days N`, `--since YYYY-MM-DD`, `--until YYYY-MM-DD` | period (default: last 120 days); older series need a wider period |
| `--max-series N` | process at most N series (handy for a first test) |
| `--offline` | replay from the local cache without calling the API |

Global options `--dsn` and `--title-id` go before the subcommand. Imports are idempotent: re-running replaces
series already loaded. Finished series are cached in `raw/` and downloaded only once.

Other commands: `sync-teams` (team logos, short names, colors; also run by `sync`), `report` (row counts and
integrity checks), `check` (show the generated GraphQL query).

### Dashboard

```bash
make dashboard    # http://localhost:8501
```

Pages: **Series** (details, scoreboards, draft, objectives), **Teams** (ranking, profile, radar comparison,
head-to-head), **Players** (ranking, profile, trends, radar comparison), **Champions** (picks, bans, win rate), **Meta** (patch trends: duration, side win rate, champion
presence, objectives that win games, game records).
Sidebar filters (competition, stage, patch) apply to every page. Deep link to a series:
`/series?series=<id>`.

## Configuration

Set in `.env` (see `.env.example`).

| Variable | Default | Purpose |
|---|---|---|
| `GRID_API_KEY` | – | GRID API key |
| `DATABASE_URL` | – | PostgreSQL connection, shared by pipeline and dashboard |
| `POSTGRES_*`, `PGADMIN_*` | – | Docker container credentials |
| `GRID_BASE_URL` | `https://api-op.grid.gg` | API endpoint |
| `GRID_RAW_DIR` | `<project>/raw` | JSON cache directory |
| `LOL_TZ` | `Europe/Zurich` | dashboard time zone (the database stores UTC) |
| `LOL_CS_REGEX` | `minion` | unit names counted as CS |

## Project layout

```
src/grid_pipeline/   ETL package (CLI: grid-pipeline)
  spec.py              GRID fields <-> SQL columns: start here to add a stat
  client.py            GraphQL client (retries, rate limit, pagination)
  introspection.py     builds the seriesState query from the GRID schema
  cache.py, loader.py  JSON cache, transactional PostgreSQL loader
  schema.py            tables, v_* views, light migrations
  sync.py, cli.py      import orchestration, command line
dashboard/           Streamlit app: app.py, views/ (one page per file)
  lolboard/            queries.py (SQL) -> metrics.py (pure pandas) -> components, charts
tests/               pytest; the dashboard pages are tested on synthetic data (no database needed)
```

`metrics.py` has no Streamlit or SQL dependency, so it is unit-tested; only `db.py` and `queries.py` touch
PostgreSQL. The dashboard connection is read-only.

Data model: `tournaments`, `series`, `games`, `teams`, `players`, `champions`, `team_games`, `player_games`, `draft_actions`, plus views `v_series`, `v_games`, `v_player_games`, `v_draft`. Detailed stats (objectives, unit kills, inventory, multikills) are stored as `JSONB`.
Per-player counters derived from them (wards destroyed, minions, turret plates, dragons, ...) are real columns
of `player_games`, backfilled automatically on migration.

## Development

```bash
make test    # pytest
make lint    # ruff check + format check
make fmt     # auto-fix style
```

CI (`.github/workflows/ci.yml`) runs lint and tests on every push.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `exceeded your rate limit` | GRID allows 20 requests/min; the client waits and resumes. Use a shorter period to go faster |
| `only available from version 3.50` | old series: handled automatically (the field is dropped for that series) |
| `Failed to spawn: streamlit` | `.venv` was copied from elsewhere: `rm -rf .venv && uv sync --group dev` |
| Dashboard says database unavailable | `make up`, check `DATABASE_URL`; run `grid-pipeline report` to migrate an old schema |
| Missing logos | run `grid-pipeline sync-teams` (images load from the internet) |

## Limitations

- GRID Open Access exposes no player roles, nationalities, photos, healing, damage mitigation, crowd-control time or
  wards placed (wards destroyed are available); role columns are hidden when empty.
- The dashboard loads whole tables in memory (60 s cache): fine for tens of thousands of games.
- Team logos come from GRID's CDN and champion icons from Riot's Data Dragon; they are loaded at display time, not
  stored. Check their terms before any public use. Not affiliated with Riot Games or GRID.
