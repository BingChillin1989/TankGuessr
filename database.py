import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path("scores.db")


@contextmanager
def connect():
    """Open the database, save changes when done, and always close it."""
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create the tables, and add any columns that older databases lack."""
    with connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")   # readers don't block writers
        conn.execute("CREATE INDEX IF NOT EXISTS idx_scores_rank ON scores (guild_id, points DESC)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scores (
                guild_id   INTEGER NOT NULL,
                user_id    INTEGER NOT NULL,
                points     INTEGER NOT NULL DEFAULT 0,
                wins       INTEGER NOT NULL DEFAULT 0,
                best_time  REAL,
                total_time REAL    NOT NULL DEFAULT 0,
                timed_wins INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            )
        """)

        # Which tanks each player has guessed (one row per player per tank)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS guessed_tanks (
                guild_id  INTEGER NOT NULL,
                user_id   INTEGER NOT NULL,
                tank_name TEXT    NOT NULL,
                PRIMARY KEY (guild_id, user_id, tank_name)
            )
        """)

        # How often each tank appeared and was guessed (per server)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tank_stats (
                guild_id    INTEGER NOT NULL,
                tank_name   TEXT    NOT NULL,
                appearances INTEGER NOT NULL DEFAULT 0,
                correct     INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, tank_name)
            )
        """)

        # Migration: add columns that an older scores table doesn't have yet
        existing = {row[1] for row in conn.execute("PRAGMA table_info(scores)")}
        new_columns = {
            "total_time": "REAL NOT NULL DEFAULT 0",
            "timed_wins": "INTEGER NOT NULL DEFAULT 0",
        }
        for name, definition in new_columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE scores ADD COLUMN {name} {definition}")


def add_win(guild_id: int, user_id: int, points: int, seconds: float, tank_name: str):
    """Record a win: points, time, and which tank was guessed."""
    with connect() as conn:
        conn.execute("""
            INSERT INTO scores (guild_id, user_id, points, wins, best_time,
                                total_time, timed_wins)
            VALUES (?, ?, ?, 1, ?, ?, 1)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET
                points     = points + excluded.points,
                wins       = wins + 1,
                best_time  = MIN(COALESCE(best_time, excluded.best_time),
                                 excluded.best_time),
                total_time = total_time + excluded.total_time,
                timed_wins = timed_wins + 1
        """, (guild_id, user_id, points, seconds, seconds))

        # OR IGNORE: guessing the same tank again doesn't add a second row
        conn.execute("""
            INSERT OR IGNORE INTO guessed_tanks (guild_id, user_id, tank_name)
            VALUES (?, ?, ?)
            """,
            (guild_id, user_id, tank_name),
        )
        conn.execute("""
            INSERT INTO tank_stats (guild_id, tank_name, correct)
            VALUES (?, ?, 1)
            ON CONFLICT(guild_id, tank_name) DO UPDATE SET correct = correct + 1
            """, 
            (guild_id, tank_name),
        )


def get_profile(guild_id: int, user_id: int):
    """Return a dict of a player's stats, or None if they've never won."""
    with connect() as conn:
        row = conn.execute(
            "SELECT points, wins, best_time, total_time, timed_wins "
            "FROM scores WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        if row is None:
            return None
        points, wins, best_time, total_time, timed_wins = row

        rank = conn.execute(
            "SELECT COUNT(*) + 1 FROM scores WHERE guild_id = ? AND points > ?",
            (guild_id, points),
        ).fetchone()[0]

        total_players = conn.execute(
            "SELECT COUNT(*) FROM scores WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()[0]

        guessed = {
            r[0] for r in conn.execute(
                "SELECT tank_name FROM guessed_tanks "
                "WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
        }

    return {
        "points": points,
        "wins": wins,
        "rank": rank,
        "total_players": total_players,
        "best_time": best_time,
        "avg_time": total_time / timed_wins if timed_wins else None,
        "guessed_tanks": guessed,
    }


def get_standing(guild_id: int, user_id: int):
    """Return (total_points, rank, points_to_next_rank) or None.
    points_to_next_rank is None if the player is already #1."""
    with connect() as conn:
        row = conn.execute(
            "SELECT points FROM scores WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        if row is None:
            return None
        points = row[0]

        rank = conn.execute(
            "SELECT COUNT(*) + 1 FROM scores WHERE guild_id = ? AND points > ?",
            (guild_id, points),
        ).fetchone()[0]

        above = conn.execute(
            "SELECT MIN(points) FROM scores WHERE guild_id = ? AND points > ?",
            (guild_id, points),
        ).fetchone()[0]

    gap = None if above is None else above - points
    return points, rank, gap


def get_leaderboard(guild_id: int, limit: int = 10):
    """Return a list of (user_id, points, wins), best player first."""
    with connect() as conn:
        return conn.execute(
            "SELECT user_id, points, wins FROM scores "
            "WHERE guild_id = ? ORDER BY points DESC LIMIT ?",
            (guild_id, limit),
        ).fetchall()


def add_appearance(guild_id: int, tank_name: str):
    """Count one round in which this tank was shown."""
    with connect() as conn:
        conn.execute("""
            INSERT INTO tank_stats (guild_id, tank_name, appearances)
            VALUES (?, ?, 1)
            ON CONFLICT(guild_id, tank_name) DO UPDATE SET appearances = appearances + 1
        """, (guild_id, tank_name))


def get_tank_stats(guild_id: int, tank_name: str) -> tuple[int, int]:
    """Return (appearances, correct) for a tank, (0, 0) if never shown."""
    with connect() as conn:
        row = conn.execute(
            "SELECT appearances, correct FROM tank_stats "
            "WHERE guild_id = ? AND tank_name = ?",
            (guild_id, tank_name),
        ).fetchone()
    return row if row else (0, 0)


def get_all_tank_stats(guild_id: int) -> dict[str, tuple[int, int]]:
    """Return {tank_name: (appearances, correct)} for every tank shown in a server."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT tank_name, appearances, correct FROM tank_stats WHERE guild_id = ?",
            (guild_id,),
        ).fetchall()
    return {name: (appearances, correct) for name, appearances, correct in rows}


def delete_guild(guild_id: int):
    """Remove everything stored for one server."""
    with connect() as conn:
        for table in ("scores", "guessed_tanks", "tank_stats"):
            conn.execute(f"DELETE FROM {table} WHERE guild_id = ?", (guild_id,))