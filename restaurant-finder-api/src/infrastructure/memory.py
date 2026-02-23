"""
Local SQLite-backed memory + LangGraph AsyncSqliteSaver checkpointer.
"""

import os
import random
import sqlite3
import threading
import time
from typing import Any, Protocol, runtime_checkable

import aiosqlite

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from loguru import logger

from src.config import settings


_memory_instance: "ShortTermMemory | None" = None


@runtime_checkable
class MemoryProvider(Protocol):
    """Abstraction for short-term memory backends."""

    def retrieve_specific_memories(
        self,
        query: str,
        actor_id: str,
        session_id: str,
        memory_types: list[str],
        top_k: int = 5,
    ) -> dict[str, list[dict[str, Any]]]:
        ...

    def retrieve_memories(
        self,
        query: str,
        actor_id: str,
        session_id: str,
        top_k: int = 5,
    ) -> dict[str, list[dict[str, Any]]]:
        ...

    def process_turn(
        self,
        actor_id: str,
        session_id: str,
        user_input: str,
        agent_response: str,
    ) -> dict[str, Any]:
        ...

    def list_memories_for_ui(
        self,
        actor_id: str,
        session_id: str,
        limit_per_category: int,
        categories: list[str],
    ) -> dict[str, dict[str, Any]]:
        ...

    async def get_async_checkpointer(self) -> AsyncSqliteSaver:
        ...


def _get_sqlite_memory() -> "ShortTermMemory":
    global _memory_instance
    if _memory_instance is None:
        _memory_instance = ShortTermMemory()
    return _memory_instance


def get_memory_provider() -> MemoryProvider:
    """Return the configured memory backend (defaults to SQLite)."""
    backend = (settings.MEMORY_BACKEND or "sqlite").lower()

    if backend == "sqlite":
        return _get_sqlite_memory()

    logger.warning(f"Memory backend '{backend}' not implemented, falling back to sqlite")
    return _get_sqlite_memory()


def get_memory_instance() -> "ShortTermMemory":
    return _get_sqlite_memory()


class ShortTermMemory:
    def __init__(self):
        db_path = settings.MEMORY_DB_PATH
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
        self._db_path = db_path
        self._lock = threading.RLock()
        # Use a shared connection for synchronous work with a higher timeout to reduce SQLITE_BUSY
        self._conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30.0)
        self._conn.row_factory = sqlite3.Row
        # Reduce lock contention for concurrent threads
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA busy_timeout=30000;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA temp_store=MEMORY;")
        self._ensure_tables()
        logger.info(f"Using local memory DB at {db_path}")

    def _ensure_tables(self):
        with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_id TEXT,
                    session_id TEXT,
                    category TEXT,
                    content TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cur.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_memories_lookup
                ON memories(category, actor_id, session_id, id DESC)
                """
            )
            self._conn.commit()

    async def get_async_checkpointer(self) -> AsyncSqliteSaver:
        """Return a fresh async checkpointer instance with its own aiosqlite connection."""
        conn = await aiosqlite.connect(self._db_path, timeout=30.0)
        await conn.execute("PRAGMA journal_mode=WAL;")
        await conn.execute("PRAGMA busy_timeout=30000;")
        await conn.execute("PRAGMA synchronous=NORMAL;")
        return AsyncSqliteSaver(conn)

    def retrieve_specific_memories(
        self,
        query: str,
        actor_id: str,
        session_id: str,
        memory_types: list[str],
        top_k: int = 5,
    ) -> dict[str, list[dict[str, Any]]]:
        result: dict[str, list[dict[str, Any]]] = {}
        with self._lock:
            cur = self._conn.cursor()
            for category in memory_types:
                cur.execute(
                    """
                    SELECT content FROM memories
                    WHERE category = ? AND (actor_id = ? OR session_id = ?)
                    ORDER BY id DESC LIMIT ?
                    """,
                    (category, actor_id, session_id, top_k),
                )
                rows = cur.fetchall()
                result[category] = [dict(content=row["content"]) for row in rows]
        return result

    def retrieve_memories(
        self,
        query: str,
        actor_id: str,
        session_id: str,
        top_k: int = 5,
    ) -> dict[str, list[dict[str, Any]]]:
        return self.retrieve_specific_memories(
            query=query,
            actor_id=actor_id,
            session_id=session_id,
            memory_types=["preferences", "facts", "summaries"],
            top_k=top_k,
        )

    def process_turn(
        self,
        actor_id: str,
        session_id: str,
        user_input: str,
        agent_response: str,
    ) -> dict[str, Any]:
        for attempt in range(8):
            try:
                with self._lock:
                    cur = self._conn.cursor()
                    # Simple heuristic storage
                    cur.execute(
                        "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
                        (actor_id, session_id, "summaries", agent_response),
                    )
                    cur.execute(
                        "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
                        (actor_id, session_id, "facts", user_input),
                    )
                    self._conn.commit()
                return {"success": True}
            except sqlite3.OperationalError as e:
                # Handle transient SQLITE_BUSY / locked database
                if "locked" in str(e).lower() and attempt < 7:
                    try:
                        with self._lock:
                            self._conn.rollback()
                    except sqlite3.Error:
                        pass
                    backoff = min(3.0, 0.2 * (2**attempt))
                    jitter = random.uniform(0, 0.05)
                    time.sleep(backoff + jitter)
                    continue
                try:
                    with self._lock:
                        self._conn.rollback()
                except sqlite3.Error:
                    pass
                logger.error(f"Failed to save memory: {e}")
                return {"success": False, "error": str(e)}
            except Exception as e:
                try:
                    with self._lock:
                        self._conn.rollback()
                except sqlite3.Error:
                    pass
                logger.error(f"Failed to save memory: {e}")
                return {"success": False, "error": str(e)}

    def list_memories_for_ui(
        self,
        actor_id: str,
        session_id: str,
        limit_per_category: int,
        categories: list[str],
    ) -> dict[str, dict[str, Any]]:
        """List memory rows for UI inspection across same-user and same-session scope."""
        result: dict[str, dict[str, Any]] = {}
        safe_limit = max(1, int(limit_per_category))

        with self._lock:
            cur = self._conn.cursor()
            for category in categories:
                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM memories
                    WHERE category = ? AND (actor_id = ? OR session_id = ?)
                    """,
                    (category, actor_id, session_id),
                )
                total_row = cur.fetchone()
                total = int(total_row["total"]) if total_row is not None else 0

                cur.execute(
                    """
                    SELECT id, category, content, created_at, session_id
                    FROM memories
                    WHERE category = ? AND (actor_id = ? OR session_id = ?)
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (category, actor_id, session_id, safe_limit),
                )
                rows = cur.fetchall()
                items = [
                    {
                        "id": int(row["id"]),
                        "category": str(row["category"]),
                        "content": str(row["content"]),
                        "created_at": str(row["created_at"]),
                        "session_id": str(row["session_id"]),
                    }
                    for row in rows
                ]
                result[category] = {"total": total, "items": items}

        return result

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except Exception:
                pass
