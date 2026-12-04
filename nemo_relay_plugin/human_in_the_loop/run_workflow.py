"""Start the triage agent, then approve or deny the tool calls that wait for a person."""

import asyncio
import os

from temporalio.client import Client, WorkflowHandle
from temporalio.nemo_relay import (
    APPROVE_TOOL_UPDATE,
    TOOL_APPROVALS_QUERY,
    ToolApprovalDecision,
    ToolApprovalLedger,
)

from nemo_relay_plugin.human_in_the_loop.workflow import (
    TASK_QUEUE,
    FleetTriageWorkflow,
    TriageRequest,
)

NIM_MODEL = os.environ.get("NIM_MODEL", "nvidia/nemotron-3-super-120b-a12b")


# @@@SNIPSTART python-nemo-relay-human-in-the-loop-decide
async def decide_pending_approvals(handle: WorkflowHandle) -> None:
    """Show each tool call that waits for a person, and send the person's decision."""
    ledger = await handle.query(TOOL_APPROVALS_QUERY, result_type=ToolApprovalLedger)
    for pending in ledger.pending.values():
        print(f"\n{pending.tool_name} needs an approval: {pending.reason}")
        print(f"  arguments: {pending.args}")
        answer = await asyncio.to_thread(input, "  Approve? [y/N] ")
        await handle.execute_update(
            APPROVE_TOOL_UPDATE,
            # A decision is for the one tool call that tool_call_id names.
            ToolApprovalDecision(
                tool_call_id=pending.tool_call_id,
                approved=answer.strip().lower() == "y",
                approver="fleet-lead",
            ),
        )


# @@@SNIPEND


async def main() -> None:
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))

    handle = await client.start_workflow(
        FleetTriageWorkflow.run,
        TriageRequest(
            prompt="Triage the fleet and open a ticket for each unhealthy node.",
            model=NIM_MODEL,
        ),
        id="nemo-relay-human-in-the-loop",
        task_queue=TASK_QUEUE,
    )
    print("Workflow started. Waiting for the agent...")

    result = asyncio.ensure_future(handle.result())
    while not result.done():
        await decide_pending_approvals(handle)
        await asyncio.wait([result], timeout=1)
    print(f"\nResult: {result.result()}")


if __name__ == "__main__":
    asyncio.run(main())
