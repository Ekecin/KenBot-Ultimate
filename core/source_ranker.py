
import json
import re
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY_PATH = PROJECT_ROOT / "config" / "source_registry.json"

SOURCE_SCORES = {
    "official_documentation": 100,
    "official_primary_source": 90,
    "official_github_repository": 85,
    "official_github_organization": 75,
    "secondary_source": 50,
    "unknown_source": 30,
}


def load_source_registry(registry_path=None):
    """Load and validate the local source registry."""
    path = Path(registry_path or DEFAULT_REGISTRY_PATH)

    with path.open("r", encoding="utf-8") as file:
        registry = json.load(file)

    if not isinstance(registry, dict):
        raise ValueError("Source registry must be a JSON object.")

    if not isinstance(registry.get("entities"), list):
        raise ValueError("Source registry must contain an entities list.")

    return registry


def normalize_text(value):
    """Normalize text for consistent matching."""
    return re.sub(r"\s+", " ", str(value or "").lower()).strip()


def normalize_domain(domain):
    """Normalize a domain without accepting URL suffix spoofing."""
    domain = normalize_text(domain)

    if "://" in domain:
        domain = urlparse(domain).hostname or ""

    return domain.strip(".").removeprefix("www.")


def domain_matches(host, registered_domain):
    """Match an exact domain or a genuine subdomain."""
    host = normalize_domain(host)
    registered_domain = normalize_domain(registered_domain)

    return bool(
        host
        and registered_domain
        and (
            host == registered_domain
            or host.endswith("." + registered_domain)
        )
    )


def find_matching_entities(query, registry):
    """Find every registry entity explicitly mentioned in a query."""
    query = normalize_text(query)

    if not query:
        return []

    matches = []

    for entity in registry.get("entities", []):
        matched_keywords = []

        for keyword in entity.get("keywords", []):
            keyword = normalize_text(keyword)

            if not keyword:
                continue

            pattern = r"(?<!\w)" + re.escape(keyword) + r"(?!\w)"

            if re.search(pattern, query):
                matched_keywords.append(keyword)

        if matched_keywords:
            matches.append({
                "entity": entity,
                "matched_keywords": matched_keywords,
                "specificity": max(map(len, matched_keywords)),
            })

    matches.sort(
        key=lambda item: (
            item["specificity"],
            len(item["matched_keywords"]),
        ),
        reverse=True,
    )

    return [item["entity"] for item in matches]


def find_matching_entity(query, registry):
    """Backward-compatible helper returning the strongest match."""
    matches = find_matching_entities(query, registry)
    return matches[0] if matches else None


def get_github_repository(url):
    """Extract a GitHub owner/repository pair."""
    parsed = urlparse(url)

    if (parsed.hostname or "").lower() != "github.com":
        return None

    parts = [
        part for part in parsed.path.strip("/").split("/")
        if part
    ]

    if len(parts) < 2:
        return None

    owner = parts[0].lower()
    repository = parts[1].lower()

    reserved_routes = {
        "settings",
        "organizations",
        "marketplace",
        "features",
        "topics",
        "collections",
        "sponsors",
        "login",
        "signup",
    }

    if owner in reserved_routes:
        return None

    if repository.endswith(".git"):
        repository = repository[:-4]

    return f"{owner}/{repository}"


def classify_source(url, query, registry=None):
    """Classify a URL against every entity mentioned in the query."""
    if registry is None:
        registry = load_source_registry()

    parsed = urlparse(str(url or ""))

    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return {
            "source_type": "unknown_source",
            "matched_entity": None,
            "matched_entities": [],
            "source_reason": "Invalid or unsupported URL.",
        }

    host = parsed.hostname.lower().rstrip(".")
    entities = find_matching_entities(query, registry)

    if not entities:
        return {
            "source_type": "unknown_source",
            "matched_entity": None,
            "matched_entities": [],
            "source_reason": "No matching entity found in the source registry.",
        }

    repository = get_github_repository(str(url or ""))

    for entity in entities:
        entity_name = entity.get("name")

        for registered_domain in entity.get("official_domains", []):
            registered_domain = normalize_domain(registered_domain)

            if domain_matches(host, registered_domain):
                is_documentation = (
                    host.startswith("docs.")
                    or "/docs" in parsed.path.lower()
                    or "/documentation" in parsed.path.lower()
                )

                if is_documentation:
                    source_type = "official_documentation"
                    reason = (
                        f"Domain matches the registered official "
                        f"documentation for {entity_name}."
                    )
                else:
                    source_type = "official_primary_source"
                    reason = (
                        f"Domain matches the registered official "
                        f"domain for {entity_name}."
                    )

                return {
                    "source_type": source_type,
                    "matched_entity": entity_name,
                    "matched_entities": [entity_name],
                    "source_reason": reason,
                }

        if repository:
            owner, _ = repository.split("/", 1)

            for official_repository in entity.get(
                "official_repositories", []
            ):
                official_repository = normalize_text(
                    official_repository
                ).strip("/")

                if "/" in official_repository:
                    if repository == official_repository:
                        return {
                            "source_type": "official_github_repository",
                            "matched_entity": entity_name,
                            "matched_entities": [entity_name],
                            "source_reason": (
                                f"Exact GitHub repository match "
                                f"for {entity_name}."
                            ),
                        }

                elif owner == official_repository:
                    return {
                        "source_type": "official_github_organization",
                        "matched_entity": entity_name,
                        "matched_entities": [entity_name],
                        "source_reason": (
                            f"GitHub organisation matches the "
                            f"registered organisation for {entity_name}. "
                            "The individual repository is not separately verified."
                        ),
                    }

    entity_names = [entity.get("name") for entity in entities]

    return {
        "source_type": "secondary_source",
        "matched_entity": None,
        "matched_entities": entity_names,
        "source_reason": (
            "The URL is not registered as an official source "
            "for any entity mentioned in the research query."
        ),
    }


def rank_sources(results, query, registry=None):
    """Rank search results before selecting pages to read."""
    if registry is None:
        registry = load_source_registry()

    ranked_results = []

    for original_position, result in enumerate(results):
        if not isinstance(result, dict):
            continue

        item = dict(result)

        classification = classify_source(
            url=item.get("url", ""),
            query=query,
            registry=registry,
        )

        source_type = classification["source_type"]

        item.update(classification)
        item["source_rank_score"] = SOURCE_SCORES.get(
            source_type,
            SOURCE_SCORES["unknown_source"],
        )

        item["_original_position"] = original_position
        ranked_results.append(item)

    ranked_results.sort(
        key=lambda item: (
            item["source_rank_score"],
            -item["_original_position"],
        ),
        reverse=True,
    )

    for item in ranked_results:
        item.pop("_original_position", None)

    return ranked_results
