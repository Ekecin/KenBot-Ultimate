
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.memory import MemoryManager


class FakeEmbeddingClient:
    """Deterministic embedding client for isolated memory tests."""

    def __init__(self):
        self.model = "test-embedding-v1"
        self.vectors = {}
        self.calls = []
        self.fail = False

    def embed(self, text):
        self.calls.append(text)

        if self.fail:
            raise RuntimeError("Embedding service unavailable")

        return self.vectors.get(text, [1.0, 0.0])


class TestMemoryManager(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "test_memory.db"

        self.embedding_client = FakeEmbeddingClient()

        self.embedding_patcher = patch(
            "core.memory.EmbeddingClient",
            return_value=self.embedding_client,
        )
        self.embedding_patcher.start()

        self.memory = MemoryManager(database_path)

    def tearDown(self):
        self.embedding_patcher.stop()
        self.temp_dir.cleanup()

    def test_save_and_list_memory(self):
        memory_id = self.memory.save(
            "KenBot is a local AI assistant.",
            category="project",
        )

        memories = self.memory.list_all()

        self.assertEqual(len(memories), 1)
        self.assertEqual(memories[0]["id"], memory_id)
        self.assertEqual(
            memories[0]["content"],
            "KenBot is a local AI assistant.",
        )
        self.assertEqual(memories[0]["category"], "project")

    def test_relevant_memory_is_retrieved(self):
        self.memory.save(
            "KenBot is a local AI agent.",
            category="project",
        )

        results = self.memory.search_relevant(
            "Tell me about KenBot local AI agent."
        )

        self.assertEqual(len(results), 1)
        self.assertIn("KenBot", results[0]["content"])

    def test_relevant_memory_ranks_above_unrelated_memory(self):
        relevant = "KenBot is a local AI agent."
        unrelated = "A recipe for vegetable soup."

        self.embedding_client.vectors = {
            "KenBot local AI agent": [1.0, 0.0],
            relevant: [1.0, 0.0],
            unrelated: [0.0, 1.0],
        }

        self.memory.save(relevant, category="project")
        self.memory.save(unrelated, category="general")

        results = self.memory.search_relevant(
            "KenBot local AI agent"
        )

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0]["content"], relevant)

    def test_outdated_embedding_is_regenerated(self):
        content = "KenBot is my personal AI project."

        memory_id = self.memory.save(
            content,
            category="project",
        )

        original_call_count = self.embedding_client.calls.count(
            content
        )

        self.embedding_client.model = "test-embedding-v2"

        results = self.memory.search_relevant(
            "KenBot personal AI project"
        )

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(
            self.embedding_client.calls.count(content),
            original_call_count + 1,
        )

        with self.memory.connect() as connection:
            row = connection.execute(
                """
                SELECT model
                FROM memory_embeddings
                WHERE memory_id = ?
                """,
                (memory_id,),
            ).fetchone()

        self.assertEqual(row["model"], "test-embedding-v2")

    def test_delete_removes_memory_and_embedding(self):
        memory_id = self.memory.save(
            "Temporary memory",
            category="general",
        )

        deleted = self.memory.delete(memory_id)

        self.assertTrue(deleted)

        with self.memory.connect() as connection:
            memory_count = connection.execute(
                "SELECT COUNT(*) FROM memories WHERE id = ?",
                (memory_id,),
            ).fetchone()[0]

            embedding_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM memory_embeddings
                WHERE memory_id = ?
                """,
                (memory_id,),
            ).fetchone()[0]

        self.assertEqual(memory_count, 0)
        self.assertEqual(embedding_count, 0)

    def test_foreign_keys_are_enabled(self):
        with self.memory.connect() as connection:
            enabled = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()[0]

            self.assertEqual(enabled, 1)

            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute(
                    """
                    INSERT INTO memory_embeddings
                    (memory_id, embedding, model, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        999999,
                        "[1.0, 0.0]",
                        "test-embedding-v1",
                        "2026-01-01T00:00:00+00:00",
                    ),
                )

    def test_keyword_retrieval_when_embeddings_are_unavailable(self):
        content = "KenBot is my personal AI project."

        self.memory.save(content, category="project")

        self.embedding_client.fail = True

        results = self.memory.search_relevant(
            "KenBot personal AI project"
        )

        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0]["content"], content)


if __name__ == "__main__":
    unittest.main()
