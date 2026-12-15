
from dataclasses import dataclass
from typing import Any, Callable

from core.permissions import PermissionController, PermissionStatus


@dataclass
class ToolResult:
    status: str
    tool: str
    reason: str
    output: Any = None


class ToolExecutor:
    """
    Executes registered tools only after permission checks.

    Tool registration must be performed by trusted application code,
    never by an AI-generated instruction.
    """

    def __init__(
        self,
        permission_controller: PermissionController,
        approval_callback: Callable | None = None,
    ):
        self.permissions = permission_controller
        self.approval_callback = approval_callback
        self.tools = {}

    def register_tool(
        self,
        name: str,
        action: str,
        handler: Callable,
        target_argument: str | None = None,
        description: str = "",
        parameters: dict | None = None,
    ):
        if name in self.tools:
            raise ValueError(f"Tool already registered: {name}")

        if not callable(handler):
            raise TypeError("Tool handler must be callable.")

        self.tools[name] = {
            "action": action,
            "handler": handler,
            "target_argument": target_argument,
            "description": description,
            "parameters": parameters or {},
        }

    def execute(self, name: str, **kwargs) -> ToolResult:
        tool = self.tools.get(name)

        if tool is None:
            return ToolResult(
                status="denied",
                tool=name,
                reason="This tool is not registered.",
            )

        target = None
        target_argument = tool["target_argument"]

        if target_argument:
            target = kwargs.get(target_argument)

        decision = self.permissions.check(
            tool["action"],
            target=target,
        )

        if decision.status == PermissionStatus.DENY:
            return ToolResult(
                status="denied",
                tool=name,
                reason=decision.reason,
            )

        if decision.status == PermissionStatus.REQUIRE_APPROVAL:
            if self.approval_callback is None:
                return ToolResult(
                    status="approval_required",
                    tool=name,
                    reason=decision.reason,
                )

            approved = self.approval_callback(decision)

            if approved is not True:
                return ToolResult(
                    status="approval_denied",
                    tool=name,
                    reason="User approval was not granted.",
                )

        try:
            output = tool["handler"](**kwargs)

            return ToolResult(
                status="completed",
                tool=name,
                reason="Permission check passed and execution completed.",
                output=output,
            )

        except Exception as error:
            return ToolResult(
                status="failed",
                tool=name,
                reason=str(error),
            )
