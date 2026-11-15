"""SQLite storage: users, login sessions and summary history (standard library only)."""
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = os.environ.get("DB_PATH", str(ROOT / "data" / "app.db"))
HISTORY_LIMIT = 100  # newest summaries kept per user

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    source TEXT NOT NULL,
    length TEXT NOT NULL,
    sentences TEXT NOT NULL,
    keywords TEXT NOT NULL,
    stats TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_summaries_user ON summaries(user_id, created_at DESC);
"""


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with db() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)


def _item(row, full: bool) -> dict:
    sentences = json.loads(row["sentences"])
    out = {
        "id": row["id"],
        "source": row["source"],
        "length": row["length"],
        "created_at": row["created_at"],
        "stats": json.loads(row["stats"]),
        "preview": " ".join(sentences)[:140],
    }
    if full:
        out.update(sentences=sentences, summary=" ".join(sentences), keywords=json.loads(row["keywords"]))
    return out


def save_summary(user_id: int, source: str, length: str, sentences, keywords, stats) -> int:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO summaries (user_id, source, length, sentences, keywords, stats, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, source[:200], length, json.dumps(sentences), json.dumps(keywords),
             json.dumps(stats), int(time.time())),
        )
        conn.execute(
            "DELETE FROM summaries WHERE user_id = ? AND id NOT IN "
            "(SELECT id FROM summaries WHERE user_id = ? ORDER BY id DESC LIMIT ?)",
            (user_id, user_id, HISTORY_LIMIT),
        )
        return cur.lastrowid


def list_history(user_id: int) -> list[dict]:
    with db() as conn:
        rows = conn.execute("SELECT * FROM summaries WHERE user_id = ? ORDER BY id DESC", (user_id,)).fetchall()
    return [_item(r, full=False) for r in rows]


def get_summary(user_id: int, item_id: int):
    with db() as conn:
        row = conn.execute("SELECT * FROM summaries WHERE id = ? AND user_id = ?", (item_id, user_id)).fetchone()
    return _item(row, full=True) if row else None


def delete_summary(user_id: int, item_id: int) -> bool:
    with db() as conn:
        return conn.execute("DELETE FROM summaries WHERE id = ? AND user_id = ?", (item_id, user_id)).rowcount > 0


def clear_history(user_id: int) -> None:
    with db() as conn:
        conn.execute("DELETE FROM summaries WHERE user_id = ?", (user_id,))
