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
    """Create the scores table if it doesn't exist yet."""
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scores (
                guild_id  INTEGER NOT NULL,
                user_id   INTEGER NOT NULL,
                points    INTEGER NOT NULL DEFAULT 0,
                wins      INTEGER NOT NULL DEFAULT 0,
                best_time REAL,
                PRIMARY KEY (guild_id, user_id)
            )
        """)


def add_win(guild_id: int, user_id: int, points: int, seconds: float):
    """Add points and a win for a player, creating their row if needed."""
    with connect() as conn:
        conn.execute("""
            INSERT INTO scores (guild_id, user_id, points, wins, best_time)
            VALUES (?, ?, ?, 1, ?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET
                points    = points + excluded.points,
                wins      = wins + 1,
                best_time = MIN(COALESCE(best_time, excluded.best_time),
                                excluded.best_time)
        """, (guild_id, user_id, points, seconds))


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