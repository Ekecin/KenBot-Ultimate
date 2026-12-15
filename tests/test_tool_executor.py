
import unittest
from pathlib import Path

from core.permissions import PermissionController
from core.tool_executor import ToolExecutor


class TestToolExecutor(unittest.TestCase):

    def setUp(self):
        self.workspace = Path(__file__).resolve().parent.parent
        self.permissions = PermissionController(self.workspace)
        self.executor = ToolExecutor(self.permissions)

        self.executor.register_tool(
            "search",
            "web_search",
            lambda: "Search completed",
        )

    def test_registered_web_search_executes(self):
        result = self.executor.execute("search")

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.output, "Search completed")

    def test_paid_action_requires_approval(self):
        executed = []

        self.executor.register_tool(
            "paid",
            "paid_api_request",
            lambda: executed.append(True),
        )

        result = self.executor.execute("paid")

        self.assertEqual(result.status, "approval_required")
        self.assertEqual(executed, [])

    def test_approved_action_executes(self):
        executor = ToolExecutor(
            self.permissions,
            approval_callback=lambda decision: True,
        )

        executor.register_tool(
            "paid",
            "paid_api_request",
            lambda: "Payment API called",
        )

        result = executor.execute("paid")

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.output, "Payment API called")

    def test_rejected_action_does_not_execute(self):
        executor = ToolExecutor(
            self.permissions,
            approval_callback=lambda decision: False,
        )

        executor.register_tool(
            "paid",
            "paid_api_request",
            lambda: "Should not execute",
        )

        result = executor.execute("paid")

        self.assertEqual(result.status, "approval_denied")

    def test_unregistered_tool_is_denied(self):
        result = self.executor.execute("unknown")

        self.assertEqual(result.status, "denied")

    def test_outside_workspace_access_is_denied(self):
        self.executor.register_tool(
            "read",
            "read_file",
            lambda path: "File read",
            target_argument="path",
        )

        result = self.executor.execute(
            "read",
            path=self.workspace.parent / "outside.txt",
        )

        self.assertEqual(result.status, "denied")

    def test_handler_errors_are_captured(self):
        self.executor.register_tool(
            "broken",
            "web_search",
            lambda: 1 / 0,
        )

        result = self.executor.execute("broken")

        self.assertEqual(result.status, "failed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
