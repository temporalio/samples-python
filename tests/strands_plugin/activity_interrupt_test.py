import uuid
from collections.abc import AsyncIterable
from typing import Any

import pytest
import temporalio.strands_agents._plugin as _plugin_module
from strands.types.streaming import StreamEvent
from temporalio.client import Client
from temporalio.strands_agents import StrandsPlugin
from temporalio.worker import Worker

from strands_plugin.activity_interrupt.workflow import (
    ActivityInterruptWorkflow,
    delete_thing,
    record_answer,
)
from tests.strands_plugin._mock_model import MockModel


class OneDelete(MockModel):
    """Asks for one delete, then replies with the tool result."""

    async def stream(self, *args: Any, **kwargs: Any) -> AsyncIterable[StreamEvent]:
        messages = args[0]
        if len(messages) == 1:
            self._responses = [{"name": "delete_thing", "input": {"name": "system"}}]
        else:
            self._responses = [
                messages[-1]["content"][0]["toolResult"]["content"][0]["text"]
            ]
        async for event in super().stream():
            yield event


async def test_activity_interrupt_follows_each_answer(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_plugin_module, "BedrockModel", lambda *a, **kw: OneDelete([]))

    task_queue = f"strands-activity-interrupt-{uuid.uuid4()}"
    plugin = StrandsPlugin()

    config = client.config()
    config["plugins"] = [*config["plugins"], plugin]
    client = Client(**config)

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[ActivityInterruptWorkflow],
        activities=[delete_thing, record_answer],
        max_cached_workflows=0,
    ):
        # The approval in the first run must not carry over to the second.
        for answer, expected in (
            ("approve", "deleted system\n"),
            ("deny", "delete of 'system' was denied\n"),
        ):
            handle = await client.start_workflow(
                ActivityInterruptWorkflow.run,
                "Delete the system user.",
                id=f"strands-activity-interrupt-{uuid.uuid4()}",
                task_queue=task_queue,
            )
            await handle.signal(ActivityInterruptWorkflow.approve, answer)
            assert await handle.result() == expected
