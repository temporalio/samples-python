from claude_agent_sdk import (
    ClaudeAgentOptions,
    ResultMessage,
)
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient


@workflow.defn
class OpenTelemetryWorkflow:
    @workflow.run
    async def run(self, prompt: str) -> str:
        return await self.ask(prompt)

    def options(self) -> ClaudeAgentOptions:
        return ClaudeAgentOptions(
            setting_sources=[],
            allowed_tools=["Bash"],
        )

    async def ask(self, prompt: str) -> str:
        """Answer the prompt. The client redoes the turn if Claude Code or its Worker is lost."""
        client = TemporalClaudeSDKClient(self.options())
        async with client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    return message.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")
