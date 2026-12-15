
"""Offline tests for KenBot's research coordinator."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core.research_coordinator import ResearchCoordinator


class FakeExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, tool_name, **arguments):
        self.calls.append((tool_name, arguments))

        if tool_name == "web_search":
            query = arguments["query"].lower()

            if "python" in query and "ollama" not in query:
                results = [
                    {
                        "title": "Python Documentation",
                        "url": "https://docs.python.org/3/",
                        "snippet": "Official Python documentation",
                    }
                ]
            elif "ollama" in query and "python" not in query:
                results = [
                    {
                        "title": "Ollama Documentation",
                        "url": "https://docs.ollama.com/",
                        "snippet": "Official Ollama documentation",
                    }
                ]
            else:
                results = []

            return SimpleNamespace(
                status="completed",
                tool=tool_name,
                reason="",
                output=results,
            )

        if tool_name == "read_webpage":
            url = arguments["url"]

            if "python.org" in url:
                content = "Python programming language documentation."
                title = "Python Documentation"
            else:
                content = "Ollama local language model documentation."
                title = "Ollama Documentation"

            return SimpleNamespace(
                status="completed",
                tool=tool_name,
                reason="",
                output={
                    "title": title,
                    "url": url,
                    "content": content,
                },
            )

        raise AssertionError(f"Unexpected tool: {tool_name}")


class ResearchCoordinatorTests(unittest.TestCase):
    def test_multi_subject_coverage(self):
        executor = FakeExecutor()
        coordinator = ResearchCoordinator(executor)

        report = coordinator.research(
            "Research Python and Ollama. "
            "Prioritise their official documentation.",
            max_pages=3,
        )

        self.assertEqual(
            report.plan.subjects,
            ["Python", "Ollama"],
        )

        self.assertTrue(
            report.coverage["all_subjects_have_evidence"]
        )

        self.assertEqual(len(report.pages), 2)

        self.assertEqual(
            {page["subject"] for page in report.pages},
            {"Python", "Ollama"},
        )

        self.assertEqual(
            len({
                page["url"]
                for page in report.pages
            }),
            2,
        )

    def test_missing_subject_is_reported(self):
        executor = FakeExecutor()
        coordinator = ResearchCoordinator(executor)

        with patch(
            "core.research_coordinator.rank_sources",
            side_effect=lambda results, query: [
                item for item in results
                if "python.org" in item["url"]
            ],
        ):
            report = coordinator.research(
                "Research Python and Ollama.",
                max_pages=3,
            )

        self.assertIn(
            "Ollama",
            report.coverage["missing_subjects"],
        )

    def test_search_budget_is_bounded(self):
        executor = FakeExecutor()
        coordinator = ResearchCoordinator(executor)

        report = coordinator.research(
            "Research Python and Ollama.",
            max_queries=100,
            max_pages=100,
        )

        self.assertLessEqual(
            report.searches_attempted,
            8,
        )

        self.assertLessEqual(
            report.reads_attempted,
            12,
        )

        self.assertLessEqual(
            len(report.pages),
            5,
        )


if __name__ == "__main__":
    unittest.main()
