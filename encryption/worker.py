import argparse
import asyncio
import dataclasses

import temporalio.converter
from temporalio import workflow
from temporalio.client import Client
from temporalio.envconfig import ClientConfig
from temporalio.worker import Worker

# The workflow sandbox cannot re-import cryptography's native bindings, so pass
# the codec modules through. The workflow itself does not use them.
with workflow.unsafe.imports_passed_through():
    from encryption.codec import EncryptionCodec
    from encryption.post_quantum_codec import PostQuantumEncryptionCodec


@workflow.defn(name="Workflow")
class GreetingWorkflow:
    @workflow.run
    async def run(self, name: str) -> str:
        return f"Hello, {name}"


interrupt_event = asyncio.Event()


async def main(post_quantum: bool = False) -> None:
    config = ClientConfig.load_client_connect_config()
    config.setdefault("target_host", "localhost:7233")
    # Connect client
    client = await Client.connect(
        **config,
        # Use the default converter, but change the codec
        data_converter=dataclasses.replace(
            temporalio.converter.default(),
            payload_codec=PostQuantumEncryptionCodec()
            if post_quantum
            else EncryptionCodec(),
        ),
    )

    # Run a worker for the workflow
    async with Worker(
        client,
        task_queue="encryption-task-queue",
        workflows=[GreetingWorkflow],
    ):
        # Wait until interrupted
        print("Worker started, ctrl+c to exit")
        await interrupt_event.wait()
        print("Shutting down")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--post-quantum",
        action="store_true",
        help="Use the ML-KEM-768 + AES-256-GCM codec instead of plain AES-256-GCM",
    )
    args = parser.parse_args()
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(main(args.post_quantum))
    except KeyboardInterrupt:
        interrupt_event.set()
        loop.run_until_complete(loop.shutdown_asyncgens())
