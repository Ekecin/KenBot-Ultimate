
"""Deterministic, bounded research planning and coverage evaluation for KenBot.

No model calls, network requests, or third-party dependencies.
The coordinator is responsible for executing planned searches and reading pages.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

from core.source_ranker import find_matching_entities, load_source_registry

MAX_SUBJECTS = 4
MAX_QUERIES = 8
MAX_QUERY_LENGTH = 500
MAX_PAGES = 5

_STOPWORDS = frozenset(
    "a an and are as at be by can compare comparison detailed do "
    "explain find for from give how i in information into is it me "
    "of on or please provide research show sources study tell the "
    "their these this to use using versus vs what which with about "
    "overview comprehensive thorough official documentation independent "
    "supporting context prioritize prioritise".split()
)

_DIRECTIVES = re.compile(
    r"\b(?:prioriti[sz]e|prefer|focus on|use|include|exclude|avoid|"
    r"only|compare|versus|vs\.?|official|independent|documentation|"
    r"sources|recent|latest|current)\b",
    re.I,
)

_SUBJECT_PREFIX = re.compile(
    r"^\s*(?:please\s+)?(?:research|investigate|study|compare|"
    r"explain|analyse|analyze|look up|find information (?:on|about)|"
    r"tell me about)\s+",
    re.I,
)

_SPLIT = re.compile(
    r"\s*(?:,|\band\b|\bversus\b|\bvs\.?\b|"
    r"\bcompared (?:with|to)\b|&)\s*",
    re.I,
)


def _clean(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _unique(values: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []

    for value in values:
        value = _clean(value)
        key = value.casefold()

        if value and key not in seen:
            seen.add(key)
            output.append(value)

    return output


def _trim_query(value: str) -> str:
    value = _clean(value)

    if len(value) <= MAX_QUERY_LENGTH:
        return value

    return value[:MAX_QUERY_LENGTH].rsplit(" ", 1)[0].strip()


def _extract_explicit_subjects(question: str) -> list[str]:
    """Conservative fallback for clear enumerations, not general NER."""
    text = _SUBJECT_PREFIX.sub("", question).strip()

    text = re.split(
        r"[.!?;]|\b(?:prioriti[sz]e|using|with sources|"
        r"focus on|include|exclude|avoid)\b",
        text,
        maxsplit=1,
        flags=re.I,
    )[0]

    if not re.search(
        r",|\band\b|\bversus\b|\bvs\.?\b|&",
        text,
        re.I,
    ):
        return []

    chunks = _SPLIT.split(text)

    if not 2 <= len(chunks) <= MAX_SUBJECTS:
        return []

    subjects: list[str] = []

    for chunk in chunks:
        chunk = _clean(chunk).strip(" .,:;\"'()")
        words = chunk.split()

        if not 1 <= len(words) <= 5 or len(chunk) > 65:
            return []

        if any(
            word.casefold().strip(".,") in _STOPWORDS
            for word in words
        ):
            return []

        subjects.append(chunk)

    return _unique(subjects)


def identify_research_subjects(
    question: str,
    registry: Mapping[str, Any] | None = None,
) -> list[str]:
    question = _clean(question)

    if not question:
        return []

    if registry is None:
        registry = load_source_registry()

    matches = find_matching_entities(question, registry)

    known = _unique([
        str(item.get("name", ""))
        for item in matches
    ])

    explicit = _extract_explicit_subjects(question)

    if explicit:
        output = list(explicit)

        for name in known:
            represented = any(
                re.search(
                    r"(?<!\w)" + re.escape(name) + r"(?!\w)",
                    subject,
                    re.I,
                )
                for subject in output
            )

            if not represented:
                output.append(name)

        return _unique(output)[:MAX_SUBJECTS]

    return known[:MAX_SUBJECTS]


def _intent_flags(question: str) -> dict[str, bool]:
    q = question.casefold()

    return {
        "official_first": bool(
            re.search(
                r"\bofficial\b|\bprimary sources?\b",
                q,
            )
        ),
        "independent_support": bool(
            re.search(
                r"\bindependent\b|\bthird.party\b|"
                r"\bsecondary sources?\b",
                q,
            )
        ),
        "comparison": bool(
            re.search(
                r"\bcompare\b|\bcomparison\b|"
                r"\bversus\b|\bvs\.?\b|\bdifferences?\b",
                q,
            )
        ),
        "documentation": bool(
            re.search(
                r"\bdocs?\b|\bdocumentation\b|\breference\b",
                q,
            )
        ),
    }


@dataclass(frozen=True)
class SearchTask:
    subject: str
    query: str
    purpose: str = "general"

    def as_dict(self) -> dict[str, str]:
        return {
            "subject": self.subject,
            "query": self.query,
            "purpose": self.purpose,
        }


@dataclass
class ResearchPlan:
    question: str
    subjects: list[str]
    tasks: list[SearchTask]
    flags: dict[str, bool] = field(default_factory=dict)
    max_pages: int = 3

    @property
    def queries(self) -> list[str]:
        return [task.query for task in self.tasks]

    def as_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "subjects": list(self.subjects),
            "queries": self.queries,
            "tasks": [
                task.as_dict()
                for task in self.tasks
            ],
            "flags": dict(self.flags),
            "max_pages": self.max_pages,
        }


def build_research_plan(
    question: str,
    *,
    registry: Mapping[str, Any] | None = None,
    max_queries: int = MAX_QUERIES,
    max_pages: int = 3,
) -> ResearchPlan:
    """Build a bounded research plan without model calls."""
    question = _clean(question)

    max_queries = max(
        1,
        min(int(max_queries), MAX_QUERIES),
    )

    max_pages = max(
        1,
        min(int(max_pages), MAX_PAGES),
    )

    flags = _intent_flags(question)

    if not question:
        return ResearchPlan(
            "",
            [],
            [],
            flags,
            max_pages,
        )

    subjects = identify_research_subjects(
        question,
        registry,
    )

    if len(subjects) < 2:
        return ResearchPlan(
            question,
            subjects,
            [
                SearchTask(
                    subjects[0] if subjects else "",
                    _trim_query(question),
                    "original",
                )
            ],
            flags,
            max_pages,
        )

    tasks: list[SearchTask] = []

    for subject in subjects:
        suffix = (
            " official documentation"
            if flags["official_first"] or flags["documentation"]
            else ""
        )

        tasks.append(
            SearchTask(
                subject,
                _trim_query(subject + suffix),
                "primary",
            )
        )

    if flags["independent_support"]:
        for subject in subjects:
            tasks.append(
                SearchTask(
                    subject,
                    _trim_query(
                        subject + " independent overview analysis"
                    ),
                    "supporting",
                )
            )

    if flags["comparison"]:
        tasks.append(
            SearchTask(
                "",
                _trim_query(question),
                "comparison",
            )
        )

    tasks.append(
        SearchTask(
            "",
            _trim_query(question),
            "original",
        )
    )

    deduped: list[SearchTask] = []
    seen: set[str] = set()

    for task in tasks:
        key = task.query.casefold()

        if key not in seen and len(deduped) < max_queries:
            seen.add(key)
            deduped.append(task)

    return ResearchPlan(
        question,
        subjects,
        deduped,
        flags,
        max_pages,
    )


def plan_research_queries(
    question: str,
    registry: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Dictionary interface for existing and future callers."""
    return build_research_plan(
        question,
        registry=registry,
    ).as_dict()


def normalize_result_url(url: Any) -> str:
    """Normalize HTTP(S) URLs for search-result deduplication."""
    try:
        parsed = urlsplit(_clean(url))

        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not parsed.hostname
        ):
            return ""

        host = parsed.hostname.lower().rstrip(".")
        port = parsed.port

        default_port = (
            parsed.scheme.lower() == "https" and port == 443
        ) or (
            parsed.scheme.lower() == "http" and port == 80
        )

        if port and not default_port:
            host += f":{port}"

        query = urlencode([
            (key, value)
            for key, value in parse_qsl(
                parsed.query,
                keep_blank_values=True,
            )
            if not key.lower().startswith("utm_")
            and key.lower() not in {"fbclid", "gclid"}
        ])

        path = parsed.path.rstrip("/") or "/"

        return urlunsplit((
            parsed.scheme.lower(),
            host,
            path,
            query,
            "",
        ))

    except (ValueError, TypeError):
        return ""


def merge_search_results(
    results_by_task: Sequence[
        Sequence[Mapping[str, Any]]
    ],
) -> list[dict[str, Any]]:
    """Deduplicate search results while retaining metadata."""
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()

    for results in results_by_task:
        for item in results:
            if not isinstance(item, Mapping):
                continue

            url = normalize_result_url(item.get("url"))

            if not url or url in seen:
                continue

            seen.add(url)
            merged.append(dict(item))

    return merged


def allocate_page_budget(
    subjects: Sequence[str],
    max_pages: int,
) -> dict[str, int]:
    """Distribute page slots evenly among research subjects."""
    subjects = _unique(list(subjects))

    if not subjects:
        return {}

    max_pages = max(
        0,
        min(int(max_pages), MAX_PAGES),
    )

    base, remainder = divmod(
        max_pages,
        len(subjects),
    )

    return {
        subject: base + (
            1 if index < remainder else 0
        )
        for index, subject in enumerate(subjects)
    }


def assess_coverage(
    subjects: Sequence[str],
    pages_by_subject: Mapping[
        str,
        Sequence[Any],
    ],
) -> dict[str, Any]:
    """Report evidence availability, not factual completeness."""
    covered: list[str] = []
    missing: list[str] = []
    counts: dict[str, int] = {}

    for subject in _unique(list(subjects)):
        pages = pages_by_subject.get(subject, ())

        count = sum(
            1
            for page in pages
            if page
        )

        counts[subject] = count

        if count:
            covered.append(subject)
        else:
            missing.append(subject)

    return {
        "covered_subjects": covered,
        "missing_subjects": missing,
        "page_counts": counts,
        "all_subjects_have_evidence": (
            bool(counts) and not missing
        ),
    }
