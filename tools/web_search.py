
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"

TAVILY_ENDPOINT = "https://api.tavily.com/search"
MAX_QUERY_LENGTH = 500
MAX_RESULTS_LIMIT = 10


def _load_local_env():
    """Load project .env values without overwriting existing variables."""
    if not ENV_FILE.is_file():
        return

    try:
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()

            if not line or line.startswith("#") or "=" not in line:
                continue

            name, value = line.split("=", 1)
            name = name.strip()
            value = value.strip()

            if value.startswith(("'", '"')) and value.endswith(("'", '"')):
                value = value[1:-1]

            if name and name not in os.environ:
                os.environ[name] = value

    except OSError:
        return


def _error_result(message):
    """Return a consistent search error without exposing credentials."""
    return [{
        "title": "Search failed",
        "url": "",
        "snippet": message
    }]


def search_web(query, max_results=5, timeout=20):
    """Search the web using Tavily."""

    _load_local_env()

    query = str(query).strip()

    if not query:
        return _error_result("Please provide a search query.")

    if len(query) > MAX_QUERY_LENGTH:
        return _error_result(
            f"Search query exceeds {MAX_QUERY_LENGTH} characters."
        )

    try:
        max_results = int(max_results)
    except (TypeError, ValueError):
        max_results = 5

    max_results = max(1, min(max_results, MAX_RESULTS_LIMIT))

    try:
        timeout = max(3, min(float(timeout), 60))
    except (TypeError, ValueError):
        timeout = 20

    api_key = os.environ.get("TAVILY_API_KEY", "").strip()

    if not api_key:
        return _error_result(
            "TAVILY_API_KEY was not found. Check your project .env file."
        )

    payload = {
        "api_key": api_key,
        "query": query,
        "search_depth": "basic",
        "max_results": max_results,
        "include_answer": False
    }

    request = Request(
        TAVILY_ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json"
        },
        method="POST"
    )

    try:
        with urlopen(request, timeout=timeout) as response:
            response_data = json.loads(
                response.read().decode("utf-8")
            )

        if not isinstance(response_data, dict):
            return _error_result("Tavily returned an unexpected response.")

        results = response_data.get("results", [])

        if not isinstance(results, list):
            return _error_result("Tavily returned an invalid results list.")

        formatted_results = []

        for item in results[:max_results]:
            if not isinstance(item, dict):
                continue

            title = str(item.get("title", "Untitled")).strip()
            url = str(item.get("url", "")).strip()
            snippet = str(item.get("content", "")).strip()

            if not url.startswith(("http://", "https://")):
                continue

            formatted_results.append({
                "title": title or "Untitled",
                "url": url,
                "snippet": snippet
            })

        if not formatted_results:
            return [{
                "title": "No search results",
                "url": "",
                "snippet": (
                    "Tavily completed the search but returned "
                    "no usable results."
                )
            }]

        return formatted_results

    except HTTPError as error:
        if error.code in (401, 403):
            message = "Tavily rejected the API key. Check your .env configuration."
        elif error.code == 402:
            message = "Tavily reports insufficient credits. Search stopped."
        elif error.code == 429:
            message = "Tavily rate limit or usage limit reached. Search stopped."
        else:
            message = f"Tavily returned HTTP error {error.code}."

        return _error_result(message)

    except URLError as error:
        reason = getattr(error, "reason", str(error))

        return _error_result(
            f"Connection error: {type(error).__name__}. Reason: {reason}"
        )

    except TimeoutError as error:
        return _error_result(
            f"Request timed out: {type(error).__name__}: {error}"
        )

    except (json.JSONDecodeError, UnicodeDecodeError):
        return _error_result("Tavily returned an invalid response.")

    except Exception as error:
        return _error_result(
            f"Unexpected search error: {type(error).__name__}: {error}"
        )


if __name__ == "__main__":
    query = input("Enter a search query: ").strip()

    results = search_web(query)

    for index, result in enumerate(results, start=1):
        print(f"\n[{index}] {result['title']}")
        print(result["url"])
        print(result["snippet"])
