"""Run the LangGraph agent and count the Relay traces its three nodes reported to."""

import asyncio
import os

from temporalio.client import Client

from nemo_relay_plugin.langgraph_agent.workflow import (
    TASK_QUEUE,
    ResearchAgentWorkflow,
)


async def main() -> None:
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))

    handle = await client.start_workflow(
        ResearchAgentWorkflow.run,
        "Why does a GPU throttle when it gets hot?",
        id="nemo-relay-langgraph-agent",
        task_queue=TASK_QUEUE,
    )
    result = await handle.result()

    traces = sorted(set(result.trace_ids))
    print(f"Result: {result.answer}")
    print(f"Workflow Run ID: {handle.first_execution_run_id}")
    print(f"{len(result.trace_ids)} nodes, {len(traces)} Relay trace(s):")
    for trace_id in traces:
        print(f"  {trace_id}")


if __name__ == "__main__":
    asyncio.run(main())
