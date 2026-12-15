import json
from dataclasses import dataclass
from typing import Any

from claude_agent_sdk import (
    ClaudeAgentOptions,
    PermissionResult,
    PermissionResultAllow,
    PermissionResultDeny,
    ResultMessage,
    ToolPermissionContext,
)
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError


@dataclass
class ToolRequest:
    tool_use_id: str
    tool_name: str
    tool_input: dict[str, Any]


@workflow.defn
class HumanInTheLoopWorkflow:
    def __init__(self) -> None:
        self.pending: ToolRequest | None = None
        self.decisions: dict[str, bool] = {}

    @workflow.run
    async def run(self, task: str) -> str:
        return await self.ask(task)

    async def ask(self, prompt: str) -> str:
        """Answer the prompt."""
        options = ClaudeAgentOptions(
            # With permission_mode="default", every Bash command asks can_use_tool.
            tools=["Bash"],
            permission_mode="default",
            can_use_tool=self.ask_human,
            setting_sources=[],
        )

        async with TemporalClaudeSDKClient(options) as client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.is_error:
                        reason = message.result or "; ".join(message.errors or [])
                        raise ApplicationError(f"Claude Code failed: {reason}")

                    return message.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")

    @staticmethod
    def call_key(tool_name: str, tool_input: dict[str, Any]) -> str:
        """The key a decision is remembered under: the same call asks the same question.

        Bash's ``description`` is the model's own summary of the command, so a redone
        turn can word it differently. It's left out, so the same command isn't asked again.
        """
        if tool_name == "Bash":
            tool_input = {k: v for k, v in tool_input.items() if k != "description"}
        return json.dumps([tool_name, tool_input], sort_keys=True)

    async def ask_human(
        self, tool_name: str, tool_input: dict[str, Any], context: ToolPermissionContext
    ) -> PermissionResult:
        # A turn redone after a Worker restart asks again, so reuse the decision.
        call = self.call_key(tool_name, tool_input)
        if call not in self.decisions:
            self.pending = ToolRequest(context.tool_use_id or "", tool_name, tool_input)
            try:
                await workflow.wait_condition(lambda: call in self.decisions)
            finally:
                self.pending = None
        if self.decisions[call]:
            return PermissionResultAllow()
        return PermissionResultDeny(message="A person denied this tool call")

    @workflow.query
    def pending_tool_calls(self) -> ToolRequest | None:
        return self.pending

    @workflow.update
    def decide(self, approved: bool) -> None:
        if self.pending is None:
            # Not reachable: validate_decide rejected the Update already, and
            # nothing runs between the validator and this handler. It narrows
            # the type for the checker; an assert would fail the Workflow Task.
            raise ApplicationError("No tool call is waiting for a decision")
        # Remember the decision here, not after the wait in ask_human. That wait
        # is cancelled when Claude Code's connection is lost, and the turn
        # redone after the restart must find the decision already recorded.
        call = self.call_key(self.pending.tool_name, self.pending.tool_input)
        self.decisions[call] = approved

    @decide.validator
    def validate_decide(self, approved: bool) -> None:
        if (
            self.pending is None
            or self.call_key(self.pending.tool_name, self.pending.tool_input)
            in self.decisions
        ):
            raise ValueError("No tool call is waiting for a decision")
