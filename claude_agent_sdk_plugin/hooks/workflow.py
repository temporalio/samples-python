from datetime import timedelta

from claude_agent_sdk import (
    ClaudeAgentOptions,
    HookContext,
    HookInput,
    HookJSONOutput,
    HookMatcher,
    ResultMessage,
)
from temporalio import activity, workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError


@activity.defn
async def audit_command(command: str) -> None:
    activity.logger.info("Blocked Bash command: %s", command)


async def check_command(
    input_data: HookInput, tool_use_id: str | None, context: HookContext
) -> HookJSONOutput:
    if input_data["hook_event_name"] != "PreToolUse":
        return {}

    command = input_data["tool_input"].get("command", "")
    if "rm " not in command:
        return {}

    await workflow.execute_activity(
        audit_command, command, start_to_close_timeout=timedelta(seconds=30)
    )
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": "Commands that delete files are blocked",
        }
    }


@workflow.defn
class HooksWorkflow:
    @workflow.run
    async def run(self, task: str) -> str:
        return await self.ask(task)

    async def ask(self, prompt: str) -> str:
        """Answer the prompt."""
        options = ClaudeAgentOptions(
            tools=["Bash"],
            allowed_tools=["Bash"],
            hooks={"PreToolUse": [HookMatcher(matcher="Bash", hooks=[check_command])]},
            setting_sources=[],
        )

        client = TemporalClaudeSDKClient(
            options,
            activity_options={
                "read": {"schedule_to_start_timeout": timedelta(seconds=60)}
            },
        )
        async with client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.is_error:
                        reason = message.result or "; ".join(message.errors or [])
                        raise ApplicationError(f"Claude Code failed: {reason}")

                    return message.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")
