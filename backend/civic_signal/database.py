
import sqlite3
from pathlib import Path

# Locate the backend directory.
BACKEND_DIR = Path(__file__).resolve().parents[1]

# Store the database inside backend/data/.
DATA_DIR = BACKEND_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "civic_signal.db"


def get_connection():
    connection = sqlite3.connect(DB_PATH)

    # Enable foreign key enforcement.
    connection.execute("PRAGMA foreign_keys = ON")

    # Return rows that can be accessed by column name.
    connection.row_factory = sqlite3.Row

    return connection


def initialise_database():
    with get_connection() as connection:

        connection.executescript("""
            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                category TEXT NOT NULL,
                subtype TEXT NOT NULL,

                severity INTEGER NOT NULL
                    CHECK (severity BETWEEN 1 AND 3),

                status TEXT NOT NULL DEFAULT 'OPEN'
                    CHECK (status IN ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')),

                priority_score REAL NOT NULL DEFAULT 0,

                latitude REAL NOT NULL,
                longitude REAL NOT NULL,

                authority TEXT,
                recommended_channel TEXT,

                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                ticket_id INTEGER NOT NULL,

                description TEXT NOT NULL,
                photo_path TEXT,

                latitude REAL NOT NULL,
                longitude REAL NOT NULL,

                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (ticket_id)
                    REFERENCES tickets(id)
                    ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                ticket_id INTEGER NOT NULL,

                event_type TEXT NOT NULL,
                details TEXT,

                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (ticket_id)
                    REFERENCES tickets(id)
                    ON DELETE RESTRICT
            );

            CREATE INDEX IF NOT EXISTS idx_tickets_category_status
                ON tickets(category, status);

            CREATE INDEX IF NOT EXISTS idx_reports_ticket_id
                ON reports(ticket_id);

            CREATE INDEX IF NOT EXISTS idx_events_ticket_id
                ON events(ticket_id);
        """)


if __name__ == "__main__":
    initialise_database()
    print(f"Database initialised at: {DB_PATH}")
