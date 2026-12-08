from claude_agent_sdk import (
    ClaudeAgentOptions,
    ResultMessage,
)
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError


@workflow.defn
class OpenTelemetryWorkflow:
    @workflow.run
    async def run(self, prompt: str) -> str:
        return await self.ask(prompt)

    async def ask(self, prompt: str) -> str:
        """Answer the prompt."""
        options = ClaudeAgentOptions(
            setting_sources=[],
            allowed_tools=["Bash"],
        )

        client = TemporalClaudeSDKClient(options)
        async with client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.is_error:
                        reason = message.result or "; ".join(message.errors or [])
                        raise ApplicationError(f"Claude Code failed: {reason}")

                    return message.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")
