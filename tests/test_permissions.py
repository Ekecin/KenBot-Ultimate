
import unittest
from pathlib import Path

from core.permissions import PermissionController, PermissionStatus


class TestPermissionController(unittest.TestCase):

    def setUp(self):
        self.workspace = Path(__file__).resolve().parent.parent
        self.controller = PermissionController(self.workspace)

    def test_read_file_is_automatic(self):
        result = self.controller.check(
            "read_file", self.workspace / "README.md"
        )
        self.assertEqual(result.status, PermissionStatus.ALLOW)

    def test_web_search_is_automatic(self):
        result = self.controller.check("web_search")
        self.assertEqual(result.status, PermissionStatus.ALLOW)

    def test_shell_command_requires_approval(self):
        result = self.controller.check("run_shell_command")
        self.assertEqual(
            result.status, PermissionStatus.REQUIRE_APPROVAL
        )

    def test_paid_api_requires_approval(self):
        result = self.controller.check("paid_api_request")
        self.assertEqual(
            result.status, PermissionStatus.REQUIRE_APPROVAL
        )

    def test_outside_workspace_is_denied(self):
        result = self.controller.check(
            "read_file", self.workspace.parent / "outside.txt"
        )
        self.assertEqual(result.status, PermissionStatus.DENY)

    def test_unknown_action_requires_approval(self):
        result = self.controller.check("unknown_action")
        self.assertEqual(
            result.status, PermissionStatus.REQUIRE_APPROVAL
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
