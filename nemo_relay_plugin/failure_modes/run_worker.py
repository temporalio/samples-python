"""Worker for the failure modes sample."""

import asyncio
import os
from datetime import timedelta

from temporalio.client import Client
from temporalio.nemo_relay import NeMoRelayPlugin
from temporalio.openai_agents import ModelActivityParameters, OpenAIAgentsPlugin
from temporalio.worker import Worker

from nemo_relay_plugin.failure_modes.activities import restart_node, wipe_node
from nemo_relay_plugin.failure_modes.model import ScriptedModelProvider
from nemo_relay_plugin.failure_modes.policy import register_policy
from nemo_relay_plugin.failure_modes.workflow import TASK_QUEUE, FailureModesWorkflow
from nemo_relay_plugin.relay_events import print_relay_events


async def main() -> None:
    # The model is scripted, so turn off the OpenAI Agents SDK's own trace export.
    os.environ["OPENAI_AGENTS_DISABLE_TRACING"] = "1"

    client = await Client.connect(
        os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"),
        plugins=[
            NeMoRelayPlugin(),
            OpenAIAgentsPlugin(
                model_params=ModelActivityParameters(
                    start_to_close_timeout=timedelta(seconds=30)
                ),
                model_provider=ScriptedModelProvider(),
            ),
        ],
    )
    register_policy()
    print_relay_events()

    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[FailureModesWorkflow],
        activities=[restart_node, wipe_node],
    )
    print("Worker started. Ctrl+C to exit.")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
