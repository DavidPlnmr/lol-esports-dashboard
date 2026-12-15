import psycopg

from grid_pipeline.spec import PLAYER_JSON_MAP, STAT_MAP, TEAM_JSON_MAP


def _cols(mapping: list[tuple[str, str]], sql_type: str = "NUMERIC") -> str:
    return ",\n  ".join(f"{c} {sql_type}" for c, _ in mapping)


SCHEMA_SQL = f"""
CREATE TABLE IF NOT EXISTS tournaments (
  tournament_id TEXT PRIMARY KEY,
  name TEXT
);

CREATE TABLE IF NOT EXISTS teams (
  team_id TEXT PRIMARY KEY,
  name TEXT,
  last_seen TEXT,
  short_name TEXT,
  logo_url TEXT,
  color TEXT
);
ALTER TABLE teams ADD COLUMN IF NOT EXISTS short_name TEXT;
ALTER TABLE teams ADD COLUMN IF NOT EXISTS logo_url TEXT;
ALTER TABLE teams ADD COLUMN IF NOT EXISTS color TEXT;

CREATE TABLE IF NOT EXISTS players (
  player_id TEXT PRIMARY KEY,
  name TEXT,
  last_seen TEXT
);

CREATE TABLE IF NOT EXISTS champions (
  champion_id TEXT PRIMARY KEY,
  name TEXT
);

CREATE TABLE IF NOT EXISTS series (
  series_id TEXT PRIMARY KEY,
  tournament_id TEXT REFERENCES tournaments(tournament_id) ON DELETE SET NULL,
  format TEXT,
  started_at TEXT,
  winner_team_id TEXT REFERENCES teams(team_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS games (
  game_id TEXT PRIMARY KEY,
  series_id TEXT NOT NULL REFERENCES series(series_id) ON DELETE CASCADE,
  sequence_number INTEGER NOT NULL,
  started_at TEXT,
  duration_s DOUBLE PRECISION,
  patch TEXT,
  blue_team_id TEXT REFERENCES teams(team_id) ON DELETE SET NULL,
  red_team_id TEXT REFERENCES teams(team_id) ON DELETE SET NULL,
  winner_team_id TEXT REFERENCES teams(team_id) ON DELETE SET NULL,
  riot_game_id TEXT,
  live_game_id TEXT,
  UNIQUE (series_id, sequence_number)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_games_riot ON games(riot_game_id) WHERE riot_game_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS team_games (
  game_id TEXT NOT NULL REFERENCES games(game_id) ON DELETE CASCADE,
  team_id TEXT NOT NULL REFERENCES teams(team_id) ON DELETE CASCADE,
  side TEXT,
  won INTEGER,
  {_cols(STAT_MAP)},
  {_cols(TEAM_JSON_MAP, "JSONB")},
  PRIMARY KEY (game_id, team_id)
);

CREATE TABLE IF NOT EXISTS player_games (
  game_id TEXT NOT NULL REFERENCES games(game_id) ON DELETE CASCADE,
  team_id TEXT NOT NULL REFERENCES teams(team_id) ON DELETE CASCADE,
  player_id TEXT NOT NULL REFERENCES players(player_id) ON DELETE CASCADE,
  champion_id TEXT REFERENCES champions(champion_id) ON DELETE SET NULL,
  role TEXT,
  {_cols(STAT_MAP)},
  {_cols(PLAYER_JSON_MAP, "JSONB")},
  PRIMARY KEY (game_id, player_id)
);

CREATE TABLE IF NOT EXISTS draft_actions (
  game_id TEXT NOT NULL REFERENCES games(game_id) ON DELETE CASCADE,
  sequence_number INTEGER NOT NULL,
  phase INTEGER,
  action TEXT,
  team_id TEXT REFERENCES teams(team_id) ON DELETE SET NULL,
  champion_id TEXT REFERENCES champions(champion_id) ON DELETE SET NULL,
  PRIMARY KEY (game_id, sequence_number)
);

DROP VIEW IF EXISTS v_draft;
DROP VIEW IF EXISTS v_player_games;
DROP VIEW IF EXISTS v_games;
DROP VIEW IF EXISTS v_series;

CREATE OR REPLACE VIEW v_series AS
SELECT
  s.series_id,
  s.started_at AS series_started_at,
  s.format,
  s.tournament_id,
  tr.name AS tournament_name,
  s.winner_team_id,
  wt.name AS winner_team_name,
  COUNT(g.game_id) AS games_count
FROM series s
LEFT JOIN tournaments tr ON tr.tournament_id = s.tournament_id
LEFT JOIN teams wt       ON wt.team_id = s.winner_team_id
LEFT JOIN games g        ON g.series_id = s.series_id
GROUP BY
  s.series_id, s.started_at, s.format, s.tournament_id,
  tr.name, s.winner_team_id, wt.name;

CREATE OR REPLACE VIEW v_games AS
SELECT
  g.game_id,
  g.series_id,
  s.started_at AS series_started_at,
  s.format AS series_format,
  s.tournament_id,
  tr.name AS tournament_name,
  g.sequence_number AS game_no,
  g.started_at AS game_started_at,
  g.duration_s,
  ROUND((g.duration_s / 60.0)::numeric, 2) AS duration_min,
  g.patch,
  g.blue_team_id,
  bt.name AS blue_team_name,
  g.red_team_id,
  rt.name AS red_team_name,
  g.winner_team_id,
  wt.name AS winner_team_name,
  g.riot_game_id,
  g.live_game_id
FROM games g
JOIN series s            ON s.series_id = g.series_id
LEFT JOIN tournaments tr ON tr.tournament_id = s.tournament_id
LEFT JOIN teams bt       ON bt.team_id = g.blue_team_id
LEFT JOIN teams rt       ON rt.team_id = g.red_team_id
LEFT JOIN teams wt       ON wt.team_id = g.winner_team_id;

CREATE OR REPLACE VIEW v_player_games AS
SELECT
  g.series_id,
  s.started_at AS series_started_at,
  s.format AS series_format,
  s.tournament_id,
  tr.name AS tournament_name,
  g.sequence_number AS game_no,
  g.started_at AS game_started_at,
  g.patch,
  g.duration_s,
  pg.game_id,
  pg.team_id,
  t.name AS team,
  tg.side,
  tg.won,
  pg.player_id,
  p.name AS player,
  pg.role,
  pg.champion_id,
  c.name AS champion,
  pg.kills,
  pg.deaths,
  pg.assists,
  pg.net_worth,
  pg.total_money_earned,
  pg.first_kill,
  pg.structures_destroyed,
  pg.damage_dealt,
  pg.damage_taken,
  pg.vision_score,
  pg.experience_points,
  pg.unit_kills_json,
  pg.multikills_json,
  pg.inventory_json,
  pg.objectives_json
FROM player_games pg
JOIN games g             ON g.game_id = pg.game_id
JOIN series s            ON s.series_id = g.series_id
LEFT JOIN tournaments tr ON tr.tournament_id = s.tournament_id
LEFT JOIN team_games tg  ON tg.game_id = pg.game_id AND tg.team_id = pg.team_id
LEFT JOIN teams t        ON t.team_id = pg.team_id
LEFT JOIN players p      ON p.player_id = pg.player_id
LEFT JOIN champions c    ON c.champion_id = pg.champion_id;

CREATE OR REPLACE VIEW v_draft AS
SELECT
  d.game_id,
  g.series_id,
  s.started_at AS series_started_at,
  s.format AS series_format,
  s.tournament_id,
  tr.name AS tournament_name,
  g.sequence_number AS game_no,
  g.patch,
  d.sequence_number AS action_no,
  d.phase,
  d.action,
  d.team_id,
  t.name AS team,
  tg.side,
  d.champion_id,
  c.name AS champion
FROM draft_actions d
JOIN games g             ON g.game_id = d.game_id
JOIN series s            ON s.series_id = g.series_id
LEFT JOIN tournaments tr ON tr.tournament_id = s.tournament_id
LEFT JOIN teams t        ON t.team_id = d.team_id
LEFT JOIN team_games tg  ON tg.game_id = d.game_id AND tg.team_id = d.team_id
LEFT JOIN champions c    ON c.champion_id = d.champion_id;
"""


def connect_and_migrate(dsn: str) -> psycopg.Connection:
    conn = psycopg.connect(dsn)
    with conn.transaction():
        conn.execute(SCHEMA_SQL)
    return conn
