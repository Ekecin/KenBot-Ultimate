
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class PermissionStatus(str, Enum):
    ALLOW = "allow"
    REQUIRE_APPROVAL = "require_approval"
    DENY = "deny"


@dataclass(frozen=True)
class PermissionDecision:
    status: PermissionStatus
    action: str
    reason: str

    @property
    def allowed(self):
        return self.status == PermissionStatus.ALLOW


class PermissionController:
    """
    Central permission policy for KenBot.

    This controller evaluates actions. It does not execute them.
    Unknown actions require approval by default.
    """

    AUTOMATIC_ACTIONS = {
        "read_file",
        "list_files",
        "create_file",
        "edit_file",
        "git_status",
        "git_diff",
        "run_test",
        "run_linter",
        "web_search",
        "browse_url",
    }

    APPROVAL_ACTIONS = {
        "install_package",
        "upgrade_package",
        "uninstall_package",
        "delete_file",
        "delete_folder",
        "run_shell_command",
        "paid_api_request",
        "send_email",
        "send_message",
        "submit_form",
        "upload_file",
        "access_secret",
        "modify_security_settings",
    }

    WORKSPACE_ACTIONS = {
        "read_file",
        "list_files",
        "create_file",
        "edit_file",
        "delete_file",
        "delete_folder",
    }

    def __init__(self, workspace):
        self.workspace = Path(workspace).resolve()

    def _inside_workspace(self, target):
        try:
            resolved = Path(target).resolve()
            resolved.relative_to(self.workspace)
            return True
        except (ValueError, OSError):
            return False

    def check(self, action, target=None):
        action = action.strip().lower()

        if action in self.WORKSPACE_ACTIONS:
            if target is None:
                return PermissionDecision(
                    PermissionStatus.DENY,
                    action,
                    "A workspace path is required for this action.",
                )

            if not self._inside_workspace(target):
                return PermissionDecision(
                    PermissionStatus.DENY,
                    action,
                    "File access outside the KenBot workspace is not allowed.",
                )

        if action in self.AUTOMATIC_ACTIONS:
            return PermissionDecision(
                PermissionStatus.ALLOW,
                action,
                "This action is automatically permitted.",
            )

        if action in self.APPROVAL_ACTIONS:
            return PermissionDecision(
                PermissionStatus.REQUIRE_APPROVAL,
                action,
                "This action requires explicit user approval.",
            )

        return PermissionDecision(
            PermissionStatus.REQUIRE_APPROVAL,
            action,
            "Unknown actions require explicit approval.",
        )
