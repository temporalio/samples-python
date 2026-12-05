from datetime import timedelta

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError
from temporalio.contrib.workflow_streams import WorkflowStream


@workflow.defn
class StreamingWorkflow:
    # @@@SNIPSTART python-claude-agent-sdk-streaming-topic
    @workflow.init
    def __init__(self, prompt: str) -> None:
        self.stream = WorkflowStream()

    # @@@SNIPEND

    @workflow.run
    async def run(self, prompt: str) -> str:
        result = await self.ask(prompt)

        # Give a subscriber's last poll time to read the final events before the
        # Workflow, and its in-memory stream, completes.
        await workflow.sleep(timedelta(milliseconds=500))
        return result

    async def ask(self, prompt: str) -> str:
        """Answer the prompt."""
        options = ClaudeAgentOptions(include_partial_messages=True, setting_sources=[])
        client = TemporalClaudeSDKClient(options)
        async with client:
            # @@@SNIPSTART python-claude-agent-sdk-streaming-transport
            await client.query(prompt, query_context="events")
            # @@@SNIPEND

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.is_error:
                        raise ApplicationError(message.result or "")

                    return message.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")
