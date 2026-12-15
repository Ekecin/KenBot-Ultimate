
from contextlib import contextmanager
import json
import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from core.embeddings import EmbeddingClient


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "memory" / "kenbot.db"

STOP_WORDS = {
    "the", "and", "for", "are", "was", "were", "what",
    "when", "where", "who", "why", "how", "can", "could",
    "would", "should", "does", "did", "with", "from",
    "this", "that", "have", "has", "had", "you", "your",
    "my", "our", "about", "tell", "me", "please", "is",
    "it", "do", "of", "in", "on", "to", "a", "an"
}


def extract_keywords(text):
    words = re.findall(r"\b[a-zA-Z0-9'-]{2,}\b", text.lower())

    return [
        word for word in dict.fromkeys(words)
        if word not in STOP_WORDS
    ]


def cosine_similarity(vector_a, vector_b):
    if len(vector_a) != len(vector_b):
        return 0.0

    dot_product = sum(
        a * b for a, b in zip(vector_a, vector_b)
    )

    magnitude_a = math.sqrt(sum(a * a for a in vector_a))
    magnitude_b = math.sqrt(sum(b * b for b in vector_b))

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return dot_product / (magnitude_a * magnitude_b)


class MemoryManager:

    def __init__(self, database_path=DATABASE_PATH):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self.embedding_client = EmbeddingClient()
        self.initialize_database()

    @contextmanager
    def connect(self):
        connection = sqlite3.connect(self.database_path)

        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")

            yield connection

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    def initialize_database(self):
        with self.connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'general',
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS memory_embeddings (
                    memory_id INTEGER PRIMARY KEY,
                    embedding TEXT NOT NULL,
                    model TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (memory_id)
                        REFERENCES memories(id)
                        ON DELETE CASCADE
                )
            """)

    def save_embedding(self, memory_id, embedding):
        timestamp = datetime.now(
            timezone.utc
        ).isoformat()

        with self.connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO memory_embeddings
                (memory_id, embedding, model, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    memory_id,
                    json.dumps(embedding),
                    self.embedding_client.model,
                    timestamp
                )
            )

    def save(self, content, category="general"):
        content = content.strip()
        category = category.strip()

        if not content:
            raise ValueError("Memory content cannot be empty.")

        if not category:
            category = "general"

        timestamp = datetime.now(
            timezone.utc
        ).isoformat()

        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO memories
                (category, content, created_at)
                VALUES (?, ?, ?)
                """,
                (category, content, timestamp)
            )

            memory_id = cursor.lastrowid

        try:
            embedding = self.embedding_client.embed(content)
            self.save_embedding(memory_id, embedding)
        except (RuntimeError, ValueError):
            pass

        return memory_id

    def update_category(self, memory_id, category):
        category = category.strip().lower()

        if not category:
            raise ValueError("Memory category cannot be empty.")

        with self.connect() as connection:
            cursor = connection.execute(
                """
                UPDATE memories
                SET category = ?
                WHERE id = ?
                """,
                (category, memory_id)
            )

            return cursor.rowcount > 0

    def list_all(self):
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM memories ORDER BY id DESC"
            ).fetchall()

            return [dict(row) for row in rows]

    def search(self, keyword):
        keyword = keyword.strip()

        if not keyword:
            return []

        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM memories
                WHERE content LIKE ?
                   OR category LIKE ?
                ORDER BY id DESC
                """,
                (f"%{keyword}%", f"%{keyword}%")
            ).fetchall()

            return [dict(row) for row in rows]

    def search_relevant(self, query, limit=5):
        if not query.strip() or limit <= 0:
            return []

        keywords = set(extract_keywords(query))

        category_hints = {
            "hardware": {
                "laptop", "computer", "pc", "machine",
                "processor", "cpu", "ram", "memory",
                "storage", "graphics", "gpu", "specifications",
                "device", "system"
            },
            "project": {
                "kenbot", "project", "development",
                "build", "software", "application"
            },
            "project_capabilities": {
                "features", "capabilities", "functions",
                "abilities", "tools", "voice", "research",
                "design", "coding", "image"
            },
            "system": {
                "memory", "storage", "database",
                "saved", "remember"
            },
            "preferences": {
                "prefer", "preference", "preferences",
                "explain", "explanation", "technical",
                "teach", "learning", "learn", "examples",
                "example", "understand", "understanding",
                "simple", "concise", "detailed"
            }
        }

        preferred_categories = {
            category
            for category, hints in category_hints.items()
            if keywords.intersection(hints)
        }

        try:
            query_embedding = self.embedding_client.embed(query)
        except (RuntimeError, ValueError):
            query_embedding = None

        # Retrieve memories and embeddings in one database query.
        with self.connect() as connection:
            rows = connection.execute("""
                SELECT
                    m.*,
                    e.embedding AS stored_embedding,
                    e.model AS embedding_model
                FROM memories AS m
                LEFT JOIN memory_embeddings AS e
                    ON e.memory_id = m.id
                ORDER BY m.id DESC
            """).fetchall()

        ranked = []
        current_model = self.embedding_client.model

        for row in rows:
            memory = {
                "id": row["id"],
                "category": row["category"],
                "content": row["content"],
                "created_at": row["created_at"],
            }

            stored_embedding = None
            embedding_model = row["embedding_model"]

            # Only use embeddings created by the current model.
            if (
                row["stored_embedding"]
                and embedding_model == current_model
            ):
                try:
                    stored_embedding = json.loads(
                        row["stored_embedding"]
                    )
                except (json.JSONDecodeError, TypeError):
                    stored_embedding = None

            # Regenerate missing, invalid, or outdated embeddings.
            if stored_embedding is None and query_embedding is not None:
                try:
                    stored_embedding = self.embedding_client.embed(
                        memory["content"]
                    )

                    self.save_embedding(
                        memory["id"],
                        stored_embedding
                    )

                except (RuntimeError, ValueError):
                    stored_embedding = None

            semantic_score = 0.0

            if (
                stored_embedding is not None
                and query_embedding is not None
            ):
                semantic_score = cosine_similarity(
                    query_embedding,
                    stored_embedding
                )

            content_words = set(
                extract_keywords(
                    memory["content"] + " " + memory["category"]
                )
            )

            keyword_matches = len(
                content_words.intersection(keywords)
            )

            category_bonus = (
                0.10
                if memory["category"] in preferred_categories
                else 0.0
            )

            # Fall back to keyword retrieval when embeddings
            # cannot be generated or are unavailable.
            if query_embedding is None or stored_embedding is None:
                lexical_score = (
                    keyword_matches / max(len(keywords), 1)
                )

                combined_score = (
                    lexical_score * 0.8
                    + category_bonus
                )

                threshold = 0.20

            else:
                combined_score = (
                    semantic_score
                    + min(keyword_matches * 0.05, 0.15)
                    + category_bonus
                )

                threshold = 0.55

            if combined_score >= threshold:
                ranked.append((combined_score, memory))

        ranked.sort(
            key=lambda item: (item[0], item[1]["id"]),
            reverse=True
        )

        return [
            memory for score, memory in ranked[:limit]
        ]

    def delete(self, memory_id):
        with self.connect() as connection:
            connection.execute(
                """
                DELETE FROM memory_embeddings
                WHERE memory_id = ?
                """,
                (memory_id,)
            )

            cursor = connection.execute(
                "DELETE FROM memories WHERE id = ?",
                (memory_id,)
            )

            return cursor.rowcount > 0
