"""Worker for the hello world sample."""

import asyncio
import os

from temporalio.client import Client
from temporalio.nemo_relay import NeMoRelayPlugin
from temporalio.worker import Worker

from nemo_relay_plugin.hello_world.activities import read_temperature, write_summary
from nemo_relay_plugin.hello_world.workflow import HelloWorldWorkflow
from nemo_relay_plugin.relay_events import print_relay_events


async def main() -> None:
    # @@@SNIPSTART python-nemo-relay-hello-world-worker
    client = await Client.connect(
        os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"),
        plugins=[NeMoRelayPlugin()],
    )

    worker = Worker(
        client,
        task_queue="nemo-relay-hello-world",
        workflows=[HelloWorldWorkflow],
        activities=[read_temperature, write_summary],
    )
    # @@@SNIPEND
    print_relay_events()
    print("Worker started. Ctrl+C to exit.")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
