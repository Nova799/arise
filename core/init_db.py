import sqlite3

ARISE_CONVERSATION_SQL = """

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id VARCHAR(255) NOT NULL UNIQUE,
    user_key TEXT NOT NULL,
    chat_jid TEXT NOT NULL,
    message TEXT NOT NULL DEFAULT '{}',
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

"""


ARISE_REMINDERS_SQL = """

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_key TEXT NOT NULL,
    chat_jid TEXT NOT NULL,
    reminder_text TEXT NOT NULL,
    remind_at DATETIME NOT NULL,
    is_sent INTEGER DEFAULT 0
);        

"""


ARISE_IMAGE_LOGS_SQL = """

CREATE TABLE IF NOT EXISTS image_logs (
    id TEXT PRIMARY KEY,
    sender TEXT NOT NULL,
    caption TEXT,
    image_data BLOB NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

"""


def init_db():
    with sqlite3.connect("data/neonize.db", timeout=10.0) as db:
        cursor = db.cursor()

        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA busy_timeout=5000;")

        cursor.execute(ARISE_CONVERSATION_SQL)
        cursor.execute(ARISE_REMINDERS_SQL)
        cursor.execute(ARISE_IMAGE_LOGS_SQL)

        db.commit()
