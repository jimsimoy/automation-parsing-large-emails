"""SQLite-backed store to prevent reprocessing the same message twice."""
import sqlite3
import os
from logger import get_logger

log = get_logger(__name__)


def _connect(db_path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS processed_messages (
            message_id   TEXT PRIMARY KEY,
            mailbox      TEXT NOT NULL,
            processed_at TEXT NOT NULL DEFAULT (datetime('now'))
        )"""
    )
    conn.commit()
    return conn


def is_processed(db_path: str, message_id: str) -> bool:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM processed_messages WHERE message_id = ?", (message_id,)
        ).fetchone()
    return row is not None


def mark_processed(db_path: str, message_id: str, mailbox: str) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO processed_messages (message_id, mailbox) VALUES (?, ?)",
            (message_id, mailbox),
        )
        conn.commit()
    log.info("Marked as processed: %s (%s)", message_id, mailbox)
