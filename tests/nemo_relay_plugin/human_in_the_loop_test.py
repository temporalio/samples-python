import asyncio
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import timedelta

import pytest
from temporalio.client import Client, WorkflowHandle
from temporalio.nemo_relay import (
    APPROVE_TOOL_UPDATE,
    TOOL_APPROVALS_QUERY,
    NeMoRelayPlugin,
    PendingToolApproval,
    ToolApprovalDecision,
    ToolApprovalLedger,
)
from temporalio.openai_agents import ModelActivityParameters, OpenAIAgentsPlugin
from temporalio.openai_agents.testing import (
    ResponseBuilders,
    TestModel,
    TestModelProvider,
)
from temporalio.worker import Worker

from nemo_relay_plugin.human_in_the_loop.activities import (
    get_gpu_fleet_status,
    open_maintenance_ticket,
)
from nemo_relay_plugin.human_in_the_loop.policy import (
    deregister_policy,
    register_policy,
)
from nemo_relay_plugin.human_in_the_loop.workflow import (
    FleetTriageWorkflow,
    TriageRequest,
)

P0_TICKET = {"node_id": "dgx-03", "reason": "throttling at 96 C", "priority": "P0"}
TICKET_ACTIVITY = "nemo_relay.governed.open_maintenance_ticket"


@pytest.fixture
def policy() -> Iterator[None]:
    # Relay's guardrails are process-wide, so the test takes its policy out again.
    register_policy()
    try:
        yield
    finally:
        deregister_policy()


@asynccontextmanager
async def started(client: Client, answer: str) -> AsyncIterator[WorkflowHandle]:
    """Run the triage agent with a scripted model that asks for one P0 ticket."""
    model = TestModel.returning_responses(
        [
            ResponseBuilders.tool_call(
                "{}", "get_gpu_fleet_status", call_id="call_status", item_id="item_1"
            ),
            ResponseBuilders.tool_call(
                json.dumps(P0_TICKET),
                "open_maintenance_ticket",
                call_id="call_ticket",
                item_id="item_2",
            ),
            ResponseBuilders.output_message(answer),
        ]
    )
    config = client.config()
    config["plugins"] = [
        NeMoRelayPlugin(),
        OpenAIAgentsPlugin(
            model_params=ModelActivityParameters(
                start_to_close_timeout=timedelta(seconds=30)
            ),
            model_provider=TestModelProvider(model),
        ),
    ]
    plugged = Client(**config)
    task_queue = f"nemo-relay-human-in-the-loop-test-{uuid.uuid4()}"

    async with Worker(
        plugged,
        task_queue=task_queue,
        workflows=[FleetTriageWorkflow],
        activities=[get_gpu_fleet_status, open_maintenance_ticket],
    ):
        yield await plugged.start_workflow(
            FleetTriageWorkflow.run,
            TriageRequest(prompt="Triage the fleet.", model="scripted"),
            id=f"nemo-relay-human-in-the-loop-{uuid.uuid4()}",
            task_queue=task_queue,
        )


async def pending_approval(handle: WorkflowHandle) -> PendingToolApproval:
    for _ in range(200):
        ledger = await handle.query(
            TOOL_APPROVALS_QUERY, result_type=ToolApprovalLedger
        )
        if ledger.pending:
            return next(iter(ledger.pending.values()))
        await asyncio.sleep(0.05)
    raise AssertionError("no tool call waited for an approval")


async def decide(
    handle: WorkflowHandle, pending: PendingToolApproval, *, approved: bool
) -> None:
    await handle.execute_update(
        APPROVE_TOOL_UPDATE,
        ToolApprovalDecision(
            tool_call_id=pending.tool_call_id, approved=approved, approver="fleet-lead"
        ),
    )


async def ticket_attempts(handle: WorkflowHandle) -> list[str]:
    """Say how each start of the ticket Activity ended, in order."""
    scheduled: set[int] = set()
    outcomes: list[str] = []
    async for event in handle.fetch_history_events():
        if event.HasField("activity_task_scheduled_event_attributes"):
            attributes = event.activity_task_scheduled_event_attributes
            if attributes.activity_type.name == TICKET_ACTIVITY:
                scheduled.add(event.event_id)
        elif event.HasField("activity_task_completed_event_attributes"):
            completed = event.activity_task_completed_event_attributes
            if completed.scheduled_event_id in scheduled:
                outcomes.append("completed")
        elif event.HasField("activity_task_failed_event_attributes"):
            failed = event.activity_task_failed_event_attributes
            if failed.scheduled_event_id in scheduled:
                outcomes.append(failed.failure.application_failure_info.type)
    return outcomes


@pytest.mark.usefixtures("policy")
async def test_a_p0_ticket_opens_after_a_person_approves_it(client: Client) -> None:
    async with started(client, "Opened one P0 ticket for dgx-03.") as handle:
        pending = await pending_approval(handle)
        assert pending.tool_name == "open_maintenance_ticket"
        assert pending.args == P0_TICKET
        # The guardrail rejected the call, and the ticket Activity's own code has not run.
        assert await ticket_attempts(handle) == ["RelayApprovalRequired"]

        await decide(handle, pending, approved=True)
        assert await handle.result() == "Opened one P0 ticket for dgx-03."

    assert await ticket_attempts(handle) == ["RelayApprovalRequired", "completed"]


@pytest.mark.usefixtures("policy")
async def test_a_denied_ticket_is_not_opened(client: Client) -> None:
    async with started(client, "The P0 ticket was denied.") as handle:
        await decide(handle, await pending_approval(handle), approved=False)
        assert await handle.result() == "The P0 ticket was denied."

    assert await ticket_attempts(handle) == ["RelayApprovalRequired"]
