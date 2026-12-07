import argparse
import asyncio
import dataclasses

import temporalio.converter
from temporalio.client import Client
from temporalio.envconfig import ClientConfig

from encryption.codec import EncryptionCodec
from encryption.post_quantum_codec import PostQuantumEncryptionCodec
from encryption.worker import GreetingWorkflow


async def main(post_quantum: bool = False) -> None:
    # Load configuration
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

    # Run workflow
    result = await client.execute_workflow(
        GreetingWorkflow.run,
        "Temporal",
        id=f"encryption-workflow-id",
        task_queue="encryption-task-queue",
    )
    print(f"Workflow result: {result}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--post-quantum",
        action="store_true",
        help="Use the ML-KEM-768 + AES-256-GCM codec instead of plain AES-256-GCM",
    )
    args = parser.parse_args()
    asyncio.run(main(args.post_quantum))
