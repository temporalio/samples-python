from datetime import timedelta

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.contrib.workflow_streams import WorkflowStream
from temporalio.exceptions import ApplicationError


@workflow.defn
class StreamingWorkflow:
    @workflow.init
    def __init__(self, prompt: str) -> None:
        self.stream = WorkflowStream()

    @workflow.run
    async def run(self, prompt: str) -> str:
        result = await self.ask(prompt)

        # Give a subscriber's last poll time to read the final events before the
        # Workflow, and its in-memory stream, completes.
        await workflow.sleep(timedelta(milliseconds=500))
        return result

    async def ask(self, prompt: str) -> str:
        """Answer the prompt."""
        # @@@SNIPSTART python-claude-agent-sdk-streaming-options
        options = ClaudeAgentOptions(include_partial_messages=True, setting_sources=[])
        # @@@SNIPEND
        async with TemporalClaudeSDKClient(options) as client:
            # @@@SNIPSTART python-claude-agent-sdk-streaming-query
            await client.query(prompt, query_context="events")
            # @@@SNIPEND

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.is_error:
                        reason = message.result or "; ".join(message.errors or [])
                        raise ApplicationError(f"Claude Code failed: {reason}")

                    return message.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")
