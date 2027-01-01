import asyncio
import uuid
from collections.abc import AsyncIterable
from typing import Any

import pytest
import temporalio.strands_agents._plugin as _plugin_module
from strands.types.streaming import StreamEvent
from temporalio import activity
from temporalio.client import Client
from temporalio.strands_agents import StrandsPlugin
from temporalio.worker import (
    ActivityInboundInterceptor,
    ExecuteActivityInput,
    Interceptor,
    Worker,
)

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


class LoseFirstDeleteResult(Interceptor):
    """Fails the first delete after it finishes, as if its result never arrived."""

    def __init__(self) -> None:
        self.lost: list[Any] = []

    def intercept_activity(
        self, next: ActivityInboundInterceptor
    ) -> ActivityInboundInterceptor:
        lost = self.lost

        class Inbound(ActivityInboundInterceptor):
            async def execute_activity(self, input: ExecuteActivityInput) -> Any:
                result = await super().execute_activity(input)
                if activity.info().activity_type == "delete_thing" and not lost:
                    lost.append(result)
                    raise RuntimeError("result lost")
                return result

        return Inbound(next)


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("approve", "deleted system\n"),
        ("deny", "delete of 'system' was denied\n"),
    ],
)
async def test_activity_interrupt_retry_keeps_the_answer(
    client: Client, monkeypatch: pytest.MonkeyPatch, answer: str, expected: str
) -> None:
    monkeypatch.setattr(_plugin_module, "BedrockModel", lambda *a, **kw: OneDelete([]))

    task_queue = f"strands-activity-interrupt-{uuid.uuid4()}"
    plugin = StrandsPlugin()
    config = client.config()
    config["plugins"] = [*config["plugins"], plugin]
    client = Client(**config)
    lose_result = LoseFirstDeleteResult()

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[ActivityInterruptWorkflow],
        activities=[delete_thing, record_answer],
        interceptors=[lose_result],
        max_cached_workflows=0,
    ):
        handle = await client.start_workflow(
            ActivityInterruptWorkflow.run,
            "Delete the system user.",
            id=f"strands-activity-interrupt-{uuid.uuid4()}",
            task_queue=task_queue,
        )
        # One signal has to be enough, even though the delete runs twice.
        await handle.signal(ActivityInterruptWorkflow.approve, answer)
        assert await asyncio.wait_for(handle.result(), 20) == expected

    assert len(lose_result.lost) == 1
