"""Run the agent, then show how each tool call went, as Event History recorded it."""

import asyncio
import os

from temporalio.client import Client, WorkflowHandle

from nemo_relay_plugin.failure_modes.workflow import TASK_QUEUE, FailureModesWorkflow


async def tool_calls(handle: WorkflowHandle) -> list[str]:
    """Describe each governed tool call: its Activity type, its attempts and how it ended."""
    scheduled: dict[int, str] = {}
    attempts: dict[int, int] = {}
    lines: list[str] = []
    async for event in handle.fetch_history_events():
        if event.HasField("activity_task_scheduled_event_attributes"):
            name = event.activity_task_scheduled_event_attributes.activity_type.name
            if name.startswith("nemo_relay.governed."):
                scheduled[event.event_id] = name
        elif event.HasField("activity_task_started_event_attributes"):
            started = event.activity_task_started_event_attributes
            attempts[started.scheduled_event_id] = started.attempt
        elif event.HasField("activity_task_completed_event_attributes"):
            done = event.activity_task_completed_event_attributes.scheduled_event_id
            if done in scheduled:
                lines.append(
                    f"{scheduled[done]}: completed on attempt {attempts[done]}"
                )
        elif event.HasField("activity_task_failed_event_attributes"):
            failed = event.activity_task_failed_event_attributes
            if failed.scheduled_event_id in scheduled:
                error = failed.failure.application_failure_info.type
                lines.append(
                    f"{scheduled[failed.scheduled_event_id]}: failed with {error} "
                    f"on attempt {attempts[failed.scheduled_event_id]}, not retried"
                )
    return lines


async def main() -> None:
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))

    handle = await client.start_workflow(
        FailureModesWorkflow.run,
        "dgx-03 is stuck. Restart it, then wipe it.",
        id="nemo-relay-failure-modes",
        task_queue=TASK_QUEUE,
    )
    result = await handle.result()

    print(f"Result: {result}")
    for line in await tool_calls(handle):
        print(line)


if __name__ == "__main__":
    asyncio.run(main())
