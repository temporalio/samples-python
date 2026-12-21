"""Start the streaming workflow and print the model's updates as they arrive."""

# @@@SNIPSTART python-microsoft-agent-framework-streaming-client
import asyncio
import os
from datetime import timedelta

from agent_framework import ChatResponseUpdate
from temporalio.client import Client
from temporalio.contrib.workflow_streams import WorkflowStreamClient

from microsoft_agent_framework_plugin.streaming.workflow import (
    STREAMING_TOPIC,
    StreamingWorkflow,
)


async def main() -> None:
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))
    workflow_id = "microsoft-agent-framework-streaming"

    handle = await client.start_workflow(
        StreamingWorkflow.run,
        "Count from 1 to 5, one number per sentence.",
        id=workflow_id,
        task_queue="microsoft-agent-framework-streaming",
    )

    async def consume() -> None:
        # Each item is a ChatResponseUpdate in its dict form, or a correction
        # that repeats an update the provider completed when its stream ended.
        stream = WorkflowStreamClient.create(client, workflow_id)
        async for item in stream.subscribe(
            [STREAMING_TOPIC],
            from_offset=0,
            result_type=dict,
            poll_cooldown=timedelta(milliseconds=50),
        ):
            if item.data["type"] == "chat_response_update_correction":
                # A correction adds details such as citations to an update
                # whose text this starter already printed, so skip it.
                continue
            update = ChatResponseUpdate.from_dict(item.data)
            if update.text:
                print(update.text, end="", flush=True)

    consume_task = asyncio.create_task(consume())
    result = await handle.result()
    # Once the Workflow is complete, subscribe reads the rest of the stream
    # and then ends, so this returns with every update printed.
    await consume_task

    print()
    print(f"Final result: {result}")


if __name__ == "__main__":
    asyncio.run(main())
# @@@SNIPEND
