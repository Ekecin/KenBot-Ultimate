
"""Persistent, offline-accessible research knowledge for KenBot."""

from contextlib import contextmanager
import hashlib
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from core.memory import DATABASE_PATH


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def normalize_url(url):
    """Normalize a source URL without changing its path semantics."""
    url = str(url or "").strip()

    if not url:
        raise ValueError("Research source URL cannot be empty.")

    parsed = urlsplit(url)

    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError("Research source must use HTTP or HTTPS.")

    if not parsed.hostname:
        raise ValueError("Research source must have a hostname.")

    hostname = parsed.hostname.lower()
    port = parsed.port

    if port and not (
        (parsed.scheme.lower() == "http" and port == 80)
        or (parsed.scheme.lower() == "https" and port == 443)
    ):
        hostname = f"{hostname}:{port}"

    return urlunsplit((
        parsed.scheme.lower(),
        hostname,
        parsed.path or "/",
        parsed.query,
        "",
    ))


class ResearchMemory:
    """Store and retrieve research sources independently of chat memory."""

    def __init__(self, database_path=DATABASE_PATH):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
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
                CREATE TABLE IF NOT EXISTS research_documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    retrieved_at TEXT NOT NULL,
                    published_at TEXT,
                    verification_status TEXT NOT NULL
                        DEFAULT 'retrieved'
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS research_topics (
                    document_id INTEGER NOT NULL,
                    topic TEXT NOT NULL,
                    PRIMARY KEY (document_id, topic),
                    FOREIGN KEY (document_id)
                        REFERENCES research_documents(id)
                        ON DELETE CASCADE
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS
                    idx_research_topics_topic
                ON research_topics(topic)
            """)

    def save_document(
        self,
        url,
        title,
        content,
        topics=None,
        published_at=None,
    ):
        """Insert or update a source and its associated topics."""
        url = normalize_url(url)
        title = str(title or "").strip() or "Untitled source"
        content = str(content or "").strip()

        if not content:
            raise ValueError("Research content cannot be empty.")

        if isinstance(topics, str):
            topics = [topics]

        normalized_topics = sorted({
            str(topic).strip().lower()
            for topic in (topics or [])
            if str(topic).strip()
        })

        content_hash = hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

        timestamp = utc_now()

        with self.connect() as connection:
            connection.execute("""
                INSERT INTO research_documents (
                    url, title, content, content_hash,
                    retrieved_at, published_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    title = excluded.title,
                    content = excluded.content,
                    content_hash = excluded.content_hash,
                    retrieved_at = excluded.retrieved_at,
                    published_at = COALESCE(
                        excluded.published_at,
                        research_documents.published_at
                    ),
                    verification_status = 'retrieved'
            """, (
                url,
                title,
                content,
                content_hash,
                timestamp,
                published_at,
            ))

            row = connection.execute(
                "SELECT id FROM research_documents WHERE url = ?",
                (url,),
            ).fetchone()

            document_id = row["id"]

            for topic in normalized_topics:
                connection.execute("""
                    INSERT OR IGNORE INTO research_topics
                    (document_id, topic)
                    VALUES (?, ?)
                """, (document_id, topic))

        return document_id

    def search(self, query, limit=5):
        """Find locally saved sources without internet access."""
        query = str(query or "").strip()

        if not query:
            return []

        limit = max(1, min(int(limit), 50))

        terms = list(dict.fromkeys(
            re.findall(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", query.lower())
        ))

        if not terms:
            return []

        with self.connect() as connection:
            rows = connection.execute("""
                SELECT
                    d.id, d.url, d.title, d.content,
                    d.retrieved_at, d.published_at,
                    d.verification_status,
                    GROUP_CONCAT(t.topic, ', ') AS topics
                FROM research_documents AS d
                LEFT JOIN research_topics AS t
                    ON t.document_id = d.id
                GROUP BY d.id
            """).fetchall()

        ranked = []

        for row in rows:
            title = row["title"].lower()
            content = row["content"].lower()
            topics = (row["topics"] or "").lower()

            score = 0

            for term in terms:
                if term in title:
                    score += 5
                if term in topics:
                    score += 4
                if term in content:
                    score += 1

            if score:
                result = dict(row)
                result["score"] = score
                ranked.append(result)

        ranked.sort(
            key=lambda item: (
                -item["score"],
                -item["id"],
            )
        )

        return ranked[:limit]

    def get_document(self, document_id):
        """Retrieve a stored source by its database ID."""
        with self.connect() as connection:
            row = connection.execute("""
                SELECT *
                FROM research_documents
                WHERE id = ?
            """, (document_id,)).fetchone()

        return dict(row) if row else None

    def count_documents(self):
        with self.connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS total FROM research_documents"
            ).fetchone()

        return row["total"]

    def delete_document(self, document_id):
        """Delete a source and its associated topics."""
        with self.connect() as connection:
            cursor = connection.execute(
                "DELETE FROM research_documents WHERE id = ?",
                (document_id,),
            )

            return cursor.rowcount > 0
