"""SQLite storage for accounts, sessions, summary history and RAG conversations."""
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = os.environ.get("DB_PATH", str(ROOT / "data" / "app.db"))
HISTORY_LIMIT = 100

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
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    chunk_count INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_documents_user ON documents(user_id, created_at DESC);
CREATE TABLE IF NOT EXISTS rag_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    citations TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rag_messages_document ON rag_messages(user_id, document_id, id);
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
    out = {"id": row["id"], "source": row["source"], "length": row["length"],
           "created_at": row["created_at"], "stats": json.loads(row["stats"]),
           "preview": " ".join(sentences)[:140]}
    if full:
        out.update(sentences=sentences, summary=" ".join(sentences),
                   keywords=json.loads(row["keywords"]))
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
        rows = conn.execute("SELECT * FROM summaries WHERE user_id = ? ORDER BY id DESC",
                            (user_id,)).fetchall()
    return [_item(row, False) for row in rows]


def get_summary(user_id: int, item_id: int):
    with db() as conn:
        row = conn.execute("SELECT * FROM summaries WHERE id = ? AND user_id = ?",
                           (item_id, user_id)).fetchone()
    return _item(row, True) if row else None


def delete_summary(user_id: int, item_id: int) -> bool:
    with db() as conn:
        return conn.execute("DELETE FROM summaries WHERE id = ? AND user_id = ?",
                            (item_id, user_id)).rowcount > 0


def clear_history(user_id: int) -> None:
    with db() as conn:
        conn.execute("DELETE FROM summaries WHERE user_id = ?", (user_id,))


def save_document(document_id: str, user_id: int, filename: str, chunk_count: int) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO documents (id, user_id, filename, chunk_count, created_at) VALUES (?, ?, ?, ?, ?)",
            (document_id, user_id, filename[:240], chunk_count, int(time.time())),
        )


def list_documents(user_id: int) -> list[dict]:
    with db() as conn:
        rows = conn.execute(
            "SELECT id, filename, chunk_count, created_at FROM documents WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_document(user_id: int, document_id: str):
    with db() as conn:
        row = conn.execute(
            "SELECT id, filename, chunk_count, created_at FROM documents WHERE id = ? AND user_id = ?",
            (document_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def delete_document(user_id: int, document_id: str) -> bool:
    with db() as conn:
        return conn.execute("DELETE FROM documents WHERE id = ? AND user_id = ?",
                            (document_id, user_id)).rowcount > 0


def save_rag_message(user_id: int, document_id: str, question: str, answer: str, citations) -> int:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO rag_messages (document_id, user_id, question, answer, citations, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (document_id, user_id, question, answer, json.dumps(citations), int(time.time())),
        )
        return cur.lastrowid


def list_rag_messages(user_id: int, document_id: str, limit: int = 100) -> list[dict]:
    limit = max(1, min(int(limit), 100))
    with db() as conn:
        rows = conn.execute(
            "SELECT id, question, answer, citations, created_at FROM "
            "(SELECT id, question, answer, citations, created_at FROM rag_messages "
            "WHERE user_id = ? AND document_id = ? ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
            (user_id, document_id, limit),
        ).fetchall()
    return [{"id": row["id"], "question": row["question"], "answer": row["answer"],
             "citations": json.loads(row["citations"]), "created_at": row["created_at"]}
            for row in rows]
