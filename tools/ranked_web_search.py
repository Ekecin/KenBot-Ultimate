
"""Web-search adapter that ranks sources before page selection."""

from core.source_ranker import rank_sources
from tools.web_search import search_web


def search_ranked_web(query, max_results=8, timeout=20):
    """
    Search the web using the existing search tool, then rank
    results before they are passed to the page-selection stage.

    The existing search implementation and its error handling
    remain unchanged.
    """
    results = search_web(
        query=query,
        max_results=max_results,
        timeout=timeout,
    )

    if not results:
        return []

    return rank_sources(
        results=results,
        query=query,
    )
