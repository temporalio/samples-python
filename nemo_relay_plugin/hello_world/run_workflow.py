"""Start the hello world Workflow and compare its Run ID with the Relay trace IDs."""

import asyncio
import os

from temporalio.client import Client

from nemo_relay_plugin.hello_world.workflow import HelloWorldWorkflow


async def main() -> None:
    client = await Client.connect(os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"))

    handle = await client.start_workflow(
        HelloWorldWorkflow.run,
        "dgx-03",
        id="nemo-relay-hello-world",
        task_queue="nemo-relay-hello-world",
    )
    result = await handle.result()

    print(f"Result: {result.summary}")
    print(f"Workflow Run ID: {handle.first_execution_run_id}")
    for trace_id in result.trace_ids:
        print(f"Relay trace ID:  {trace_id}")


if __name__ == "__main__":
    asyncio.run(main())
