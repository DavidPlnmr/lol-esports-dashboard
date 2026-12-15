"""Check reports on the database content."""

import psycopg

TABLES = (
    "tournaments",
    "series",
    "games",
    "teams",
    "players",
    "champions",
    "team_games",
    "player_games",
    "draft_actions",
)

SAMPLES = {
    "v_series": "SELECT series_id, tournament_name, format, series_started_at, winner_team_name, games_count FROM v_series LIMIT 3",
    "v_games": "SELECT game_id, tournament_name, game_no, patch, blue_team_name, red_team_name, winner_team_name FROM v_games LIMIT 3",
    "v_player_games": "SELECT player, team, champion, role, kills, deaths, assists, net_worth FROM v_player_games LIMIT 5",
    "v_draft": "SELECT tournament_name, game_no, action_no, phase, action, team, champion FROM v_draft LIMIT 5",
}


def table_counts(conn: psycopg.Connection) -> dict[str, int]:
    return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}


def tournament_overview(conn: psycopg.Connection) -> list[tuple]:
    return conn.execute(
        "SELECT COALESCE(tournament_name, '<unknown>'), COUNT(*), MIN(series_started_at), MAX(series_started_at) "
        "FROM v_series GROUP BY 1 ORDER BY 3 DESC"
    ).fetchall()


def print_summary(conn: psycopg.Connection, dsn_masked: str) -> None:
    size_kb = conn.execute("SELECT pg_database_size(current_database()) / 1024.0").fetchone()[0]
    print(f"\nPostgreSQL database: {dsn_masked}  ({size_kb:.0f} KB)")
    print("Contents:", table_counts(conn))


def print_report(conn: psycopg.Connection) -> None:
    for t, n in table_counts(conn).items():
        print(f"{t:<14}{n:>7}")

    print("\nTournaments in database:")
    for name, n, first, last in tournament_overview(conn):
        print(f"  {n:>4} series  {name}  ({(first or '?')[:10]} -> {(last or '?')[:10]})")

    print("\nRole distribution (player_games):")
    for role, cnt in conn.execute(
        "SELECT COALESCE(role, '<NULL>'), COUNT(*) FROM player_games GROUP BY role ORDER BY COUNT(*) DESC"
    ):
        print(f"  {role:<12}{cnt:>7}")

    print("\nIntegrity checks:")
    bad_rosters = conn.execute(
        "SELECT COUNT(*) FROM (SELECT game_id FROM player_games GROUP BY game_id HAVING COUNT(*) <> 10) x"
    ).fetchone()[0]
    no_winner = conn.execute("SELECT COUNT(*) FROM games WHERE winner_team_id IS NULL").fetchone()[0]
    print(f"  games without 10 players: {bad_rosters}")
    print(f"  games without a winner:   {no_winner}")

    for view, sql in SAMPLES.items():
        print(f"\nSample {view}:")
        for row in conn.execute(sql):
            print(" ", row)
