
"""Bounded, multi-subject research coordination for KenBot.

This module coordinates existing tools. It does not invoke an LLM,
install packages, or bypass KenBot's permission controller.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from core.research_planner import (
    ResearchPlan,
    allocate_page_budget,
    assess_coverage,
    build_research_plan,
    normalize_result_url,
)
from core.source_ranker import rank_sources


MAX_RESULTS_PER_SEARCH = 8
MAX_SEARCH_CALLS = 8
MAX_PAGE_READS = 12
MAX_CONTENT_PER_PAGE = 3000


@dataclass
class ResearchResult:
    question: str
    plan: ResearchPlan
    pages: list[dict[str, Any]] = field(default_factory=list)
    coverage: dict[str, Any] = field(default_factory=dict)
    search_errors: list[str] = field(default_factory=list)
    read_errors: list[str] = field(default_factory=list)
    searches_attempted: int = 0
    reads_attempted: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "plan": self.plan.as_dict(),
            "pages": self.pages,
            "coverage": self.coverage,
            "search_errors": self.search_errors,
            "read_errors": self.read_errors,
            "searches_attempted": self.searches_attempted,
            "reads_attempted": self.reads_attempted,
        }


class ResearchCoordinator:
    """Execute a research plan through registered KenBot tools."""

    def __init__(self, executor):
        self.executor = executor

    def _execute(self, tool_name: str, **arguments):
        """Preserve ToolExecutor's permission and status handling."""
        return self.executor.execute(tool_name, **arguments)

    def research(
        self,
        question: str,
        *,
        max_pages: int = 3,
        max_queries: int = 8,
    ) -> ResearchResult:
        plan = build_research_plan(
            question,
            max_pages=max_pages,
            max_queries=max_queries,
        )

        report = ResearchResult(
            question=plan.question,
            plan=plan,
        )

        if not plan.tasks:
            report.coverage = assess_coverage(
                plan.subjects,
                {},
            )
            return report

        candidates: dict[str, dict[str, Any]] = {}
        subject_candidates: dict[str, list[str]] = {
            subject: [] for subject in plan.subjects
        }
        general_candidates: list[str] = []

        # Phase 1: Search all planned queries before selecting pages.
        for task in plan.tasks[:MAX_SEARCH_CALLS]:
            report.searches_attempted += 1

            try:
                result = self._execute(
                    "web_search",
                    query=task.query,
                    max_results=MAX_RESULTS_PER_SEARCH,
                )
            except Exception as error:
                report.search_errors.append(
                    f"{task.query}: {type(error).__name__}"
                )
                continue

            if result.status != "completed":
                report.search_errors.append(
                    f"{task.query}: {result.status}: {result.reason}"
                )
                continue

            items = result.output or []

            if not isinstance(items, list):
                report.search_errors.append(
                    f"{task.query}: invalid search result"
                )
                continue

            ranked = rank_sources(
                results=items,
                query=task.query,
            )

            for item in ranked:
                if not isinstance(item, dict):
                    continue

                url = normalize_result_url(item.get("url"))

                if not url:
                    continue

                if url not in candidates:
                    candidates[url] = dict(item)

                if task.subject in subject_candidates:
                    queue = subject_candidates[task.subject]
                else:
                    queue = general_candidates

                if url not in queue:
                    queue.append(url)

        # Phase 2: Allocate slots across subjects.
        pages_by_subject: dict[str, list[dict[str, Any]]] = {
            subject: [] for subject in plan.subjects
        }

        budget = allocate_page_budget(
            plan.subjects,
            plan.max_pages,
        )

        selected_urls: set[str] = set()
        attempted_urls: set[str] = set()

        def read_candidate(
            url: str,
            subject: str,
        ) -> bool:
            if (
                url in selected_urls
                or url in attempted_urls
                or report.reads_attempted >= MAX_PAGE_READS
                or len(report.pages) >= plan.max_pages
            ):
                return False

            attempted_urls.add(url)
            report.reads_attempted += 1

            try:
                result = self._execute(
                    "read_webpage",
                    url=candidates[url]["url"],
                )
            except Exception as error:
                report.read_errors.append(
                    f"{url}: {type(error).__name__}"
                )
                return False

            if result.status != "completed":
                report.read_errors.append(
                    f"{url}: {result.status}: {result.reason}"
                )
                return False

            page = result.output

            if not isinstance(page, dict):
                return False

            content = str(page.get("content", "")).strip()

            if not content:
                return False

            final_url = normalize_result_url(
                page.get("url", url)
            )

            if not final_url or final_url in selected_urls:
                return False

            selected_urls.add(final_url)

            record = {
                "title": str(
                    page.get("title", "Untitled")
                ),
                "url": page.get("url", url),
                "content": content[:MAX_CONTENT_PER_PAGE],
                "subject": subject,
            }

            report.pages.append(record)

            if subject in pages_by_subject:
                pages_by_subject[subject].append(record)

            return True

        # Give each identified subject its allocated share.
        for subject in plan.subjects:
            target = budget.get(subject, 0)

            for url in subject_candidates.get(subject, []):
                if len(pages_by_subject[subject]) >= target:
                    break

                if report.reads_attempted >= MAX_PAGE_READS:
                    break

                read_candidate(url, subject)

        # Fill unused slots with remaining relevant results.
        remaining = list(general_candidates)

        for subject in plan.subjects:
            remaining.extend(
                subject_candidates.get(subject, [])
            )

        for url in remaining:
            if (
                len(report.pages) >= plan.max_pages
                or report.reads_attempted >= MAX_PAGE_READS
            ):
                break

            read_candidate(url, "")

        report.coverage = assess_coverage(
            plan.subjects,
            pages_by_subject,
        )

        return report
