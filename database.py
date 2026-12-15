import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "dragon.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            weekly_target_points INTEGER NOT NULL DEFAULT 100
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            points INTEGER NOT NULL DEFAULT 10,
            frequency TEXT NOT NULL DEFAULT 'daily'
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS chore_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chore_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            points_earned INTEGER NOT NULL,
            completed_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (chore_id) REFERENCES chores (id),
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS grocery_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Pantry',
                store TEXT NOT NULL DEFAULT 'Woolworths',
                aisle TEXT DEFAULT NULL,
                quantity TEXT NOT NULL DEFAULT '1',
                is_checked INTEGER NOT NULL DEFAULT 0,
                in_pantry INTEGER NOT NULL DEFAULT 0,
                checked_at TEXT DEFAULT NULL,
                image_path TEXT DEFAULT NULL,
                added_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
        """)

        # Safe migration for existing databases missing in_pantry
        cols = {row["name"] for row in cursor.execute("PRAGMA table_info(grocery_items)").fetchall()}
        if "in_pantry" not in cols:
            cursor.execute("ALTER TABLE grocery_items ADD COLUMN in_pantry INTEGER NOT NULL DEFAULT 0")

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cleaning_blueprint (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                room TEXT NOT NULL,
                parent_task TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL,
                frequency TEXT NOT NULL DEFAULT 'weekly',
                stars INTEGER NOT NULL DEFAULT 1,
                assigned_member_id TEXT DEFAULT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                ecalendar_event_id TEXT DEFAULT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            )
        """)

        conn.commit()


def seed_defaults():
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) AS cnt FROM users")
        if cursor.fetchone()["cnt"] == 0:
            cursor.executemany(
                "INSERT INTO users (name, weekly_target_points) VALUES (?, ?)",
                [("Dave", 120), ("Christine", 120)],
            )

        cursor.execute("SELECT COUNT(*) AS cnt FROM chores")
        if cursor.fetchone()["cnt"] == 0:
            cursor.executemany(
                "INSERT INTO chores (title, points, frequency) VALUES (?, ?, ?)",
                [
                    ("Empty dishwasher", 15, "daily"),
                    ("Take out bins", 20, "weekly"),
                    ("Wipe kitchen benches", 10, "daily"),
                ],
            )
        conn.commit()


def get_user_performance_report(user_id: int, start_str: str, end_str: str):
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT
                u.id,
                u.name,
                u.weekly_target_points,
                COALESCE(SUM(cl.points_earned), 0) AS total_points,
                COUNT(cl.id) AS completed_count
            FROM users u
            LEFT JOIN chore_logs cl
                ON u.id = cl.user_id
                AND cl.completed_at BETWEEN ? AND ?
            WHERE u.id = ?
            GROUP BY u.id
            """,
            (start_str, end_str, user_id),
        )
        row = cursor.fetchone()
        return dict(row) if row else None
