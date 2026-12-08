from typing import Any

from temporalio.claude_agent_sdk import ConnectionHooks, Output
from temporalio.contrib.workflow_streams import WorkflowStreamClient


# @@@SNIPSTART python-claude-agent-sdk-streaming-connection-hooks
class PublishStreamEvents(ConnectionHooks):
    """Publish each stream event from Claude Code to the topic the query context names."""

    async def on_message(self, message: Output, query_context: Any) -> None:
        if message.get("type") != "stream_event" or query_context is None:
            return

        async with WorkflowStreamClient.from_within_activity() as stream:
            stream.topic(query_context).publish(message)


# @@@SNIPEND
