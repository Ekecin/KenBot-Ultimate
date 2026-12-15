
"""
KenBot Research Memory Integration

Connects research results to persistent local storage without
modifying the existing research coordinator.

No internet connection or additional packages are required.
"""

from core.research_memory import ResearchMemory


class ResearchMemoryIntegration:
    """Bridge between retrieved research and local knowledge storage."""

    def __init__(self, research_memory=None):
        self.memory = (
            research_memory
            if research_memory is not None
            else ResearchMemory()
        )

    def save_sources(self, sources, topics=None):
        """
        Persist successfully retrieved research documents.

        Expected source fields:
            url: Original webpage URL
            title: Webpage title
            content: Retrieved webpage text

        Returns a summary of saved and skipped documents.
        """
        if not isinstance(sources, (list, tuple)):
            raise TypeError("Sources must be a list or tuple.")

        saved = []
        skipped = []

        for source in sources:
            if not isinstance(source, dict):
                skipped.append({
                    "reason": "Source is not a dictionary."
                })
                continue

            url = source.get("url")
            content = source.get("content")

            if not url or not content:
                skipped.append({
                    "url": url,
                    "reason": "Missing URL or content."
                })
                continue

            try:
                document_id = self.memory.save_document(
                    url=url,
                    title=source.get("title"),
                    content=content,
                    topics=topics,
                    published_at=source.get("published_at"),
                )

                saved.append({
                    "id": document_id,
                    "url": url,
                })

            except (ValueError, TypeError) as error:
                skipped.append({
                    "url": url,
                    "reason": str(error),
                })

        return {
            "saved_count": len(saved),
            "skipped_count": len(skipped),
            "saved": saved,
            "skipped": skipped,
        }

    def retrieve(self, question, limit=5):
        """
        Retrieve locally stored research without internet access.

        Returned records retain their original source URLs and
        retrieval timestamps.
        """
        return self.memory.search(
            query=question,
            limit=limit,
        )

    def has_relevant_knowledge(self, question):
        """Check whether a question matches any saved research."""
        return bool(self.retrieve(question, limit=1))

    def get_source(self, document_id):
        """Retrieve the complete saved record for a document."""
        return self.memory.get_document(document_id)

    def delete_source(self, document_id):
        """Remove a stored research document."""
        return self.memory.delete_document(document_id)

    def statistics(self):
        """Return basic local research knowledge statistics."""
        return {
            "stored_documents": self.memory.count_documents()
        }
