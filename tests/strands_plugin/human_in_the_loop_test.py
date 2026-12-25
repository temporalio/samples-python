import asyncio
import json
import uuid
from collections.abc import AsyncIterable
from typing import Any

import pytest
import temporalio.strands_agents._plugin as _plugin_module
from strands.types.streaming import StreamEvent
from temporalio.client import Client, WorkflowHandle
from temporalio.strands_agents import StrandsPlugin
from temporalio.worker import Worker

from strands_plugin.human_in_the_loop.workflow import (
    ApprovalRequest,
    Decision,
    HumanInTheLoopWorkflow,
)
from tests.strands_plugin._mock_model import MockModel, patch_bedrock


async def next_request(
    handle: WorkflowHandle[Any, Any], after: ApprovalRequest | None = None
) -> ApprovalRequest:
    for _ in range(100):
        pending = await handle.query(HumanInTheLoopWorkflow.pending_approvals)
        if pending and pending[0] != after:
            return pending[0]
        await asyncio.sleep(0.1)
    raise AssertionError("workflow never asked for approval")


async def test_human_in_the_loop_repeated_approval_covers_one_request(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_bedrock(
        monkeypatch,
        [
            {"name": "delete_file", "input": {"path": "/tmp/first.txt"}},
            {"name": "delete_file", "input": {"path": "/tmp/second.txt"}},
            "Done!",
        ],
    )

    task_queue = f"strands-hitl-{uuid.uuid4()}"
    plugin = StrandsPlugin()

    config = client.config()
    config["plugins"] = [*config["plugins"], plugin]
    client = Client(**config)

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[HumanInTheLoopWorkflow],
        max_cached_workflows=0,
    ):
        handle = await client.start_workflow(
            HumanInTheLoopWorkflow.run,
            "Delete /tmp/first.txt and /tmp/second.txt",
            id=f"strands-hitl-{uuid.uuid4()}",
            task_queue=task_queue,
        )
        first = await next_request(handle)
        assert first.reason == "approve delete of /tmp/first.txt?"
        for _ in range(2):
            await handle.signal(
                HumanInTheLoopWorkflow.approve, Decision(first.interrupt_id, "approve")
            )

        # The repeated approval doesn't carry over to the second file.
        second = await next_request(handle, after=first)
        assert second.reason == "approve delete of /tmp/second.txt?"
        await handle.signal(
            HumanInTheLoopWorkflow.approve, Decision(second.interrupt_id, "approve")
        )
        result = await handle.result()

    assert result == "Done!\n"


class TwoDeletesInOneTurn(MockModel):
    """Asks for two deletes in one turn, then replies with the tool results."""

    async def stream(self, *args: Any, **kwargs: Any) -> AsyncIterable[StreamEvent]:
        messages = args[0]
        yield {"messageStart": {"role": "assistant"}}
        if len(messages) == 1:
            for path in ("/tmp/first.txt", "/tmp/second.txt"):
                yield {
                    "contentBlockStart": {
                        "start": {"toolUse": {"name": "delete_file", "toolUseId": path}}
                    }
                }
                tool_input = json.dumps({"path": path})
                yield {
                    "contentBlockDelta": {"delta": {"toolUse": {"input": tool_input}}}
                }
                yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "tool_use"}}
        else:
            results = [c["toolResult"]["content"][0] for c in messages[-1]["content"]]
            text = ", ".join(r["text"] for r in results if "text" in r)
            yield {"contentBlockDelta": {"delta": {"text": text}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}


async def test_human_in_the_loop_answers_each_request_in_a_turn(
    client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        _plugin_module, "BedrockModel", lambda *a, **kw: TwoDeletesInOneTurn([])
    )

    task_queue = f"strands-hitl-{uuid.uuid4()}"
    plugin = StrandsPlugin()

    config = client.config()
    config["plugins"] = [*config["plugins"], plugin]
    client = Client(**config)

    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[HumanInTheLoopWorkflow],
        max_cached_workflows=0,
    ):
        handle = await client.start_workflow(
            HumanInTheLoopWorkflow.run,
            "Delete /tmp/first.txt and /tmp/second.txt",
            id=f"strands-hitl-{uuid.uuid4()}",
            task_queue=task_queue,
        )
        await next_request(handle)
        first, second = await handle.query(HumanInTheLoopWorkflow.pending_approvals)
        await handle.signal(
            HumanInTheLoopWorkflow.approve, Decision(first.interrupt_id, "approve")
        )
        assert await handle.query(HumanInTheLoopWorkflow.pending_approvals) == [second]
        await handle.signal(
            HumanInTheLoopWorkflow.approve, Decision(second.interrupt_id, "deny")
        )
        result = await handle.result()

    assert "deleted /tmp/first.txt" in result
    assert "deleted /tmp/second.txt" not in result
