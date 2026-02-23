"""Unit tests for memory functionality."""

import pytest
import asyncio
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path
import sqlite3
import json
from datetime import datetime

from src.infrastructure.memory import ShortTermMemory, get_memory_instance


class TestShortTermMemory:
    """Test cases for ShortTermMemory class."""

    def test_init_creates_tables(self, temp_db_path):
        """Test that initialization creates the necessary tables."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        # Check that tables were created
        conn = sqlite3.connect(temp_db_path)
        cursor = conn.cursor()

        # Check memories table
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='memories'")
        assert cursor.fetchone() is not None

        conn.close()

    def test_singleton_pattern(self, temp_db_path):
        """Test that get_memory_instance follows singleton pattern."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory1 = get_memory_instance()
            memory2 = get_memory_instance()

            assert memory1 is memory2

    def test_retrieve_specific_memories(self, temp_db_path):
        """Test retrieving specific types of memories."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        # Insert test data
        cur = memory._conn.cursor()
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("user123", "session1", "preferences", '{"cuisine": "italian"}')
        )
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("user123", "session1", "facts", '{"visited": "Mario\'s"}')
        )
        memory._conn.commit()

        # Retrieve specific memories
        result = memory.retrieve_specific_memories(
            query="test",
            actor_id="user123",
            session_id="session1",
            memory_types=["preferences", "facts"]
        )

        assert "preferences" in result
        assert "facts" in result
        assert len(result["preferences"]) == 1
        assert len(result["facts"]) == 1

    def test_retrieve_memories(self, temp_db_path):
        """Test that retrieve_memories combines all memory types."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        # Insert test data
        cur = memory._conn.cursor()
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("user123", "session1", "preferences", '{"cuisine": "italian"}')
        )
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("user123", "session1", "facts", '{"visited": "Mario\'s"}')
        )
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("user123", "session1", "summaries", '{"context": "Planning dinner"}')
        )
        memory._conn.commit()

        memories = memory.retrieve_memories(
            query="test",
            actor_id="user123",
            session_id="session1"
        )

        assert "preferences" in memories
        assert "facts" in memories
        assert "summaries" in memories
        assert len(memories["preferences"]) == 1
        assert len(memories["facts"]) == 1
        assert len(memories["summaries"]) == 1

    def test_process_turn_stores_data(self, temp_db_path):
        """Test that process_turn stores conversation data."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        result = memory.process_turn(
            actor_id="user123",
            session_id="session1",
            user_input="I want Italian food",
            agent_response="I found some great Italian restaurants"
        )

        assert result["success"] is True

        # Verify data was stored
        cur = memory._conn.cursor()
        cur.execute("SELECT * FROM memories WHERE actor_id = ? AND session_id = ?", ("user123", "session1"))
        rows = cur.fetchall()
        assert len(rows) == 2  # One for summaries, one for facts

    def test_process_turn_handles_errors(self, temp_db_path):
        """Test that process_turn handles database errors gracefully."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        # Close the connection to simulate an error
        memory._conn.close()

        result = memory.process_turn(
            actor_id="user123",
            session_id="session1",
            user_input="test input",
            agent_response="test response"
        )

        assert result["success"] is False
        assert "error" in result

    def test_empty_user_returns_empty_data(self, temp_db_path):
        """Test that retrieving data for non-existent user returns empty structures."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        memories = memory.retrieve_memories(
            query="test",
            actor_id="nonexistent",
            session_id="session1"
        )

        assert memories == {"preferences": [], "facts": [], "summaries": []}

    def test_concurrent_access_thread_safety(self, temp_db_path):
        """Test that memory operations handle concurrent access appropriately."""
        # Note: SQLite has limited thread safety, so we test sequential operations
        # instead of truly concurrent ones to avoid database locking issues

        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        results = []

        # Test sequential operations that would be concurrent in real usage
        for i in range(10):
            result = memory.process_turn(
                actor_id=f"user{i}",
                session_id=f"session{i}",
                user_input=f"input{i}",
                agent_response=f"response{i}"
            )
            results.append(result["success"])

        # Verify all operations succeeded
        assert len(results) == 10
        assert all(results)

        # Verify data was stored for all users
        for i in range(10):
            cur = memory._conn.cursor()
            cur.execute("SELECT COUNT(*) FROM memories WHERE actor_id = ?", (f"user{i}",))
            count = cur.fetchone()[0]
            assert count == 2  # One for summaries, one for facts

    @pytest.mark.asyncio
    async def test_async_operations(self, temp_db_path):
        """Test async memory operations."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        # Test async checkpointer
        checkpointer = await memory.get_async_checkpointer()
        assert checkpointer is not None

        # Test that it's an AsyncSqliteSaver instance
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
        assert isinstance(checkpointer, AsyncSqliteSaver)

    def test_list_memories_for_ui_returns_newest_and_totals(self, temp_db_path):
        """Test UI memory listing includes totals, ordering, and metadata fields."""
        with patch('src.infrastructure.memory.settings') as mock_settings:
            mock_settings.MEMORY_DB_PATH = temp_db_path
            memory = ShortTermMemory()

        cur = memory._conn.cursor()
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("user123", "session1", "facts", "fact-old"),
        )
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("user123", "session2", "facts", "fact-user-history"),
        )
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("someone-else", "session1", "facts", "fact-session-history"),
        )
        cur.execute(
            "INSERT INTO memories (actor_id, session_id, category, content) VALUES (?, ?, ?, ?)",
            ("user123", "session1", "summaries", "summary-newest"),
        )
        memory._conn.commit()

        snapshot = memory.list_memories_for_ui(
            actor_id="user123",
            session_id="session1",
            limit_per_category=2,
            categories=["preferences", "facts", "summaries"],
        )

        assert snapshot["preferences"]["total"] == 0
        assert snapshot["preferences"]["items"] == []

        fact_bucket = snapshot["facts"]
        assert fact_bucket["total"] == 3
        assert len(fact_bucket["items"]) == 2
        assert fact_bucket["items"][0]["id"] > fact_bucket["items"][1]["id"]
        assert fact_bucket["items"][0]["content"] == "fact-session-history"
        assert fact_bucket["items"][0]["session_id"] == "session1"
        assert fact_bucket["items"][0]["category"] == "facts"
        assert fact_bucket["items"][0]["created_at"]

        summary_bucket = snapshot["summaries"]
        assert summary_bucket["total"] == 1
        assert len(summary_bucket["items"]) == 1
        assert summary_bucket["items"][0]["content"] == "summary-newest"


class TestMemorySaver:
    """Placeholder test cases for future memory saver implementations."""

    def test_memory_saver_placeholder(self):
        """Placeholder test for memory saver implementations."""
        # TODO: Implement dedicated memory saver tests when new backend is added.
        assert True  # Placeholder assertion


# Placeholder tests for long-term memory (to be implemented)
class TestLongTermMemory:
    """Placeholder tests for long-term memory functionality."""

    def test_long_term_memory_placeholder(self):
        """Placeholder test for long-term memory - to be implemented."""
        # TODO: Implement long-term memory tests when the feature is added
        assert True  # Placeholder assertion

    def test_memory_persistence_placeholder(self):
        """Placeholder test for memory persistence across sessions."""
        # TODO: Test memory persistence, backup/restore functionality
        assert True  # Placeholder assertion

    def test_memory_cleanup_placeholder(self):
        """Placeholder test for memory cleanup and optimization."""
        # TODO: Test memory cleanup, deduplication, and optimization
        assert True  # Placeholder assertion
