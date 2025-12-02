import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from uuid import uuid4


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "files.db"


def _utcnow_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def init_database() -> None:
    """
    Initialize the SQLite database and create all required tables if they do not exist.

    Tables:
      - files
      - users
      - sessions
      - conversations
      - messages
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS files (
                file_id      TEXT PRIMARY KEY,
                filename     TEXT NOT NULL,
                file_type    TEXT NOT NULL,
                file_size    INTEGER NOT NULL,
                chunks_count INTEGER NOT NULL,
                vectors_count INTEGER NOT NULL,
                status       TEXT NOT NULL,
                uploaded_at  TEXT NOT NULL,
                user_id      INTEGER NOT NULL
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at    TEXT NOT NULL
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL,
                token      TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                conversation_id TEXT PRIMARY KEY,
                file_id         TEXT NOT NULL,
                user_id         INTEGER NOT NULL,
                created_at      TEXT NOT NULL,
                updated_at      TEXT NOT NULL,
                FOREIGN KEY (file_id) REFERENCES files (file_id),
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                message_id     INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role           TEXT NOT NULL,
                content        TEXT NOT NULL,
                created_at     TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations (conversation_id)
            )
            """
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_files_user_id ON files(user_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON conversations(user_id)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id)"
        )

        conn.commit()


@contextmanager
def get_connection() -> Iterable[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# --------------------
# Files helpers
# --------------------

def save_file_metadata(
    file_id: str,
    filename: str,
    file_type: str,
    file_size: int,
    chunks_count: int,
    vectors_count: int,
    status: str,
    user_id: int,
) -> None:
    uploaded_at = _utcnow_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO files (
                file_id, filename, file_type, file_size,
                chunks_count, vectors_count, status,
                uploaded_at, user_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(file_id) DO UPDATE SET
                filename = excluded.filename,
                file_type = excluded.file_type,
                file_size = excluded.file_size,
                chunks_count = excluded.chunks_count,
                vectors_count = excluded.vectors_count,
                status = excluded.status,
                uploaded_at = excluded.uploaded_at,
                user_id = excluded.user_id
            """,
            (
                file_id,
                filename,
                file_type,
                file_size,
                chunks_count,
                vectors_count,
                status,
                uploaded_at,
                user_id,
            ),
        )


def get_file_metadata(file_id: str, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        if user_id is None:
            row = conn.execute(
                "SELECT * FROM files WHERE file_id = ?",
                (file_id,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM files WHERE file_id = ? AND user_id = ?",
                (file_id, user_id),
            ).fetchone()
    return dict(row) if row else None


def list_all_files(user_id: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM files WHERE user_id = ? ORDER BY uploaded_at DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_file_metadata(file_id: str, user_id: Optional[int] = None) -> None:
    with get_connection() as conn:
        if user_id is None:
            conn.execute("DELETE FROM files WHERE file_id = ?", (file_id,))
        else:
            conn.execute(
                "DELETE FROM files WHERE file_id = ? AND user_id = ?",
                (file_id, user_id),
            )


def get_file_statistics(user_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS total_files,
                COALESCE(SUM(file_size), 0) AS total_size,
                COALESCE(SUM(chunks_count), 0) AS total_chunks,
                COALESCE(SUM(vectors_count), 0) AS total_vectors
            FROM files
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()
    return dict(row) if row else {
        "total_files": 0,
        "total_size": 0,
        "total_chunks": 0,
        "total_vectors": 0,
    }


# --------------------
# Auth helpers
# --------------------

def create_user(username: str, password_hash: str) -> int:
    created_at = _utcnow_iso()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (username, password_hash, created_at)
            VALUES (?, ?, ?)
            """,
            (username, password_hash, created_at),
        )
        return int(cursor.lastrowid)


def get_user_by_username(username: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,),
        ).fetchone()
    return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def create_session(user_id: int, token: str, expires_at: str) -> int:
    created_at = _utcnow_iso()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO sessions (user_id, token, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, token, expires_at, created_at),
        )
        return int(cursor.lastrowid)


def validate_session(token: str) -> Optional[Dict[str, Any]]:
    now = _utcnow_iso()
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM sessions
            WHERE token = ? AND expires_at > ?
            """,
            (token, now),
        ).fetchone()
    return dict(row) if row else None


def get_user_by_token(token: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT u.*
            FROM users u
            JOIN sessions s ON s.user_id = u.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
    return dict(row) if row else None


def invalidate_session(token: str) -> None:
    with get_connection() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


# --------------------
# Conversation helpers
# --------------------

def create_conversation(file_id: str, user_id: int) -> str:
    conversation_id = str(uuid4())
    now = _utcnow_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO conversations (
                conversation_id, file_id, user_id, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (conversation_id, file_id, user_id, now, now),
        )
    return conversation_id


def list_conversations(user_id: int, file_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        if file_id is None:
            rows = conn.execute(
                """
                SELECT * FROM conversations
                WHERE user_id = ?
                ORDER BY updated_at DESC
                """,
                (user_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM conversations
                WHERE user_id = ? AND file_id = ?
                ORDER BY updated_at DESC
                """,
                (user_id, file_id),
            ).fetchall()
    return [dict(r) for r in rows]


def get_conversation(conversation_id: str, user_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        if user_id is None:
            row = conn.execute(
                "SELECT * FROM conversations WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM conversations
                WHERE conversation_id = ? AND user_id = ?
                """,
                (conversation_id, user_id),
            ).fetchone()
    return dict(row) if row else None


def save_message(conversation_id: str, role: str, content: str) -> int:
    created_at = _utcnow_iso()
    with get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO messages (conversation_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, role, content, created_at),
        )
        conn.execute(
            """
            UPDATE conversations
            SET updated_at = ?
            WHERE conversation_id = ?
            """,
            (created_at, conversation_id),
        )
        return int(cursor.lastrowid)


def get_conversation_messages(conversation_id: str) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC, message_id ASC
            """,
            (conversation_id,),
        ).fetchall()
    return [dict(r) for r in rows]


@dataclass
class Message:
    message_id: int
    conversation_id: str
    role: str
    content: str
    created_at: str


