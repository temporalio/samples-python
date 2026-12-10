import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from nemo_relay import subscribers
from temporalio.client import Client
from temporalio.nemo_relay import NeMoRelayPlugin
from temporalio.openai_agents import ModelActivityParameters, OpenAIAgentsPlugin
from temporalio.worker import Worker

from nemo_relay_plugin.failure_modes.activities import restart_node, wipe_node
from nemo_relay_plugin.failure_modes.model import ScriptedModelProvider
from nemo_relay_plugin.failure_modes.policy import deregister_policy, register_policy
from nemo_relay_plugin.failure_modes.run_workflow import tool_calls
from nemo_relay_plugin.failure_modes.workflow import FailureModesWorkflow


@pytest.fixture
def policy() -> Iterator[None]:
    # Relay's guardrails are process-wide, so the test takes its policy out again.
    register_policy()
    try:
        yield
    finally:
        deregister_policy()


@pytest.fixture
def relay_events() -> Iterator[list[dict[str, Any]]]:
    """Collect the Relay events this process emits during the test."""
    events: list[dict[str, Any]] = []
    name = f"test-{uuid.uuid4()}"
    subscribers.register(name, lambda event: events.append(event.to_dict()))
    try:
        yield events
    finally:
        subscribers.deregister(name)


@pytest.mark.usefixtures("policy")
async def test_a_retried_tool_and_a_blocked_tool(
    client: Client, relay_events: list[dict[str, Any]]
) -> None:
    config = client.config()
    config["plugins"] = [
        NeMoRelayPlugin(),
        OpenAIAgentsPlugin(
            model_params=ModelActivityParameters(
                start_to_close_timeout=timedelta(seconds=30)
            ),
            model_provider=ScriptedModelProvider(),
        ),
    ]
    plugged = Client(**config)
    task_queue = f"nemo-relay-failure-modes-test-{uuid.uuid4()}"

    async with Worker(
        plugged,
        task_queue=task_queue,
        workflows=[FailureModesWorkflow],
        activities=[restart_node, wipe_node],
    ):
        handle = await plugged.start_workflow(
            FailureModesWorkflow.run,
            "Restart dgx-03, then wipe it.",
            id=f"nemo-relay-failure-modes-{uuid.uuid4()}",
            task_queue=task_queue,
        )
        result = await handle.result()

    assert result == "Restarted dgx-03. Policy did not allow the wipe."
    assert await tool_calls(handle) == [
        "nemo_relay.governed.restart_node: completed on attempt 2",
        "nemo_relay.governed.wipe_node: failed with RelayGuardrailRejected "
        "on attempt 1, not retried",
    ]

    # Both attempts of the restart are in the Workflow's one Relay trace.
    await subscribers.flush_async()
    restarts = [
        event
        for event in relay_events
        if event["name"] == "RunActivity:nemo_relay.governed.restart_node"
        and event["scope_category"] == "start"
    ]
    assert [event["metadata"]["temporal.attempt"] for event in restarts] == [1, 2]
    assert {event["propagation_root_uuid"] for event in restarts} == {
        handle.first_execution_run_id
    }
