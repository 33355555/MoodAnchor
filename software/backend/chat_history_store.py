"""Local-only full chat history. Data is in SQLite and NOT encrypted at rest.

The client_id is hashed before persisting. IDs are per-session UUIDs and every
read/update/delete is scoped to that user's hash. Coze cloud retention is separate.
"""
from __future__ import annotations

from contextlib import contextmanager, closing
import re
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from memory_store import _key, MemoryValidationError

MAX_SESSIONS = 300
MAX_MESSAGES_PER_SESSION = 2000


def _uuid(value: Any) -> str:
    if not isinstance(value, str):
        raise MemoryValidationError("session_id 必须是 UUID")
    try:
        return str(uuid.UUID(value))
    except (ValueError, AttributeError):
        raise MemoryValidationError("session_id 格式不正确") from None


def _title(text: str) -> str:
    value = re.sub(r"\s+", " ", text).strip()
    value = re.split(r"[。！？\n]", value, maxsplit=1)[0]
    return (value[:25] + ("…" if len(value) > 25 else "")) or "新的聊天"


class ChatHistoryStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        original_backup = False
        if self.path.exists():
            with closing(sqlite3.connect(self.path)) as source:
                existing = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                needs_migration = any(table in existing and 'role_id' not in {r[1] for r in source.execute('PRAGMA table_info('+table+')')}
                                      for table in ('chat_sessions','chat_messages'))
                if needs_migration:
                    backup = self.path.with_name(self.path.name + '.before_roles_' + uuid.uuid4().hex + '.bak')
                    with closing(sqlite3.connect(backup)) as destination:
                        source.backup(destination)
                    original_backup = True
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id TEXT PRIMARY KEY, user_key TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '新的聊天',
                    coze_conversation_id TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS sessions_by_user
                    ON chat_sessions(user_key, updated_at DESC);
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
                    user_key TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS role_conversations (
                    session_id TEXT REFERENCES chat_sessions(id) ON DELETE CASCADE,
                    user_key TEXT NOT NULL, role_id TEXT NOT NULL, bot_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    PRIMARY KEY(session_id,user_key,role_id,bot_id)
                );
                CREATE INDEX IF NOT EXISTS messages_by_session
                    ON chat_messages(session_id, id);
            """)

        # Additive, idempotent migration; backup the original before any ALTER.
        with self._connect() as conn:
            pending = [(table, field) for table in ('chat_sessions','chat_messages') for field in ('role_id','bot_id')
                       if field not in {r[1] for r in conn.execute('PRAGMA table_info('+table+')')}]
            if pending:
                backup = self.path.with_name(self.path.name + '.before_roles_' + uuid.uuid4().hex + '.bak')
                if not original_backup:
                    with closing(sqlite3.connect(backup)) as dst:
                        conn.backup(dst)
                for table,field in pending:
                    conn.execute('ALTER TABLE '+table+' ADD COLUMN '+field+' TEXT')

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _session(row: sqlite3.Row) -> dict[str, Any]:
        return {key: row[key] for key in ("id", "title", "created_at", "updated_at", "role_id", "bot_id")}

    def list_sessions(self, client_id: str) -> list[dict[str, Any]]:
        key = _key(client_id)
        with self._lock, self._connect() as conn:
            rows = conn.execute("""SELECT s.id,s.title,s.created_at,s.updated_at,s.role_id,s.bot_id,
                (SELECT COUNT(*) FROM chat_messages m WHERE m.session_id=s.id) AS message_count
                FROM chat_sessions s WHERE s.user_key=?
                ORDER BY s.updated_at DESC,s.id DESC LIMIT ?""", (key, MAX_SESSIONS)).fetchall()
        return [{**self._session(row), "message_count": row["message_count"]} for row in rows]

    def get_session(self, client_id: str, session_id: str) -> dict[str, Any]:
        key, session_id = _key(client_id), _uuid(session_id)
        with self._lock, self._connect() as conn:
            session = conn.execute("SELECT * FROM chat_sessions WHERE id=? AND user_key=?", (session_id, key)).fetchone()
            if session is None:
                raise MemoryValidationError("未找到这段聊天")
            messages = conn.execute("""SELECT id,role,content,created_at,role_id,bot_id FROM chat_messages
                WHERE session_id=? AND user_key=? ORDER BY id""", (session_id, key)).fetchall()
        return {**self._session(session), "messages": [dict(row) for row in messages]}

    def ensure_session(self, client_id: str, session_id: str, first_message: str = "") -> str | None:
        key, session_id = _key(client_id), _uuid(session_id)
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT user_key,coze_conversation_id FROM chat_sessions WHERE id=?", (session_id,)).fetchone()
            if row:
                if row["user_key"] != key:
                    raise MemoryValidationError("无权访问此聊天")
                return row["coze_conversation_id"]
            count = conn.execute("SELECT COUNT(*) FROM chat_sessions WHERE user_key=?", (key,)).fetchone()[0]
            if count >= MAX_SESSIONS:
                raise MemoryValidationError("聊天已达到上限，请先删除部分历史聊天")
            conn.execute("INSERT INTO chat_sessions(id,user_key,title) VALUES (?,?,?)", (session_id, key, _title(first_message)))
            return None

    def append(self, client_id: str, session_id: str, role: str, content: str,
               coze_conversation_id: str | None = None, role_id: str | None = None, bot_id: str | None = None) -> None:
        key, session_id = _key(client_id), _uuid(session_id)
        if role not in ("user", "assistant"):
            raise MemoryValidationError("消息角色不正确")
        if not isinstance(content, str) or not (1 <= len(content.strip()) <= 8000):
            raise MemoryValidationError("消息内容长度不正确")
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT 1 FROM chat_sessions WHERE id=? AND user_key=?", (session_id, key)).fetchone()
            if not row:
                raise MemoryValidationError("未找到这段聊天")
            count = conn.execute("SELECT COUNT(*) FROM chat_messages WHERE session_id=?", (session_id,)).fetchone()[0]
            if count >= MAX_MESSAGES_PER_SESSION:
                raise MemoryValidationError("当前聊天已达到消息上限，请新建聊天")
            conn.execute("INSERT INTO chat_messages(session_id,user_key,role,content,role_id,bot_id) VALUES(?,?,?,?,?,?)",
                         (session_id, key, role, content.strip(), role_id, bot_id))
            if role_id and role == "assistant":
                conn.execute("UPDATE chat_sessions SET role_id=?,bot_id=? WHERE id=? AND user_key=?",(role_id,bot_id,session_id,key))
            conn.execute("""UPDATE chat_sessions SET updated_at=CURRENT_TIMESTAMP,
                coze_conversation_id=COALESCE(?,coze_conversation_id) WHERE id=? AND user_key=?""",
                (coze_conversation_id, session_id, key))

    def delete_session(self, client_id: str, session_id: str) -> bool:
        key, session_id = _key(client_id), _uuid(session_id)
        with self._lock, self._connect() as conn:
            cursor = conn.execute("DELETE FROM chat_sessions WHERE id=? AND user_key=?", (session_id, key))
        return cursor.rowcount == 1

    def role_conversation(self, client_id, session_id, role_id, bot_id):
        self.get_session(client_id, session_id)  # Ownership check.
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT conversation_id FROM role_conversations WHERE session_id=? AND user_key=? AND role_id=? AND bot_id=?", (session_id,_key(client_id),role_id,bot_id)).fetchone()
        return row[0] if row else None

    def set_role_conversation(self, client_id, session_id, role_id, bot_id, conversation_id):
        self.get_session(client_id, session_id)
        with self._lock, self._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO role_conversations VALUES(?,?,?,?,?)", (session_id,_key(client_id),role_id,bot_id,conversation_id))
