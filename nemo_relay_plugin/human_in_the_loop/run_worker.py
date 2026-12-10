"""Worker for the human-in-the-loop sample.

Model calls go to an OpenAI-compatible endpoint. The default is NVIDIA NIM, which needs
NVIDIA_API_KEY. Set NIM_BASE_URL to use another endpoint.
"""

import asyncio
import os
from datetime import timedelta

from agents import OpenAIProvider
from temporalio.client import Client
from temporalio.nemo_relay import NeMoRelayPlugin, relay_openai_client
from temporalio.openai_agents import ModelActivityParameters, OpenAIAgentsPlugin
from temporalio.worker import Worker

from nemo_relay_plugin.human_in_the_loop.activities import (
    get_gpu_fleet_status,
    open_maintenance_ticket,
)
from nemo_relay_plugin.human_in_the_loop.policy import register_policy
from nemo_relay_plugin.human_in_the_loop.workflow import (
    TASK_QUEUE,
    FleetTriageWorkflow,
)
from nemo_relay_plugin.relay_events import print_relay_events

NIM_BASE_URL = os.environ.get("NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")


async def main() -> None:
    # The model is not OpenAI's, so turn off the OpenAI Agents SDK's own trace export.
    os.environ["OPENAI_AGENTS_DISABLE_TRACING"] = "1"

    # @@@SNIPSTART python-nemo-relay-human-in-the-loop-worker
    client = await Client.connect(
        os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"),
        plugins=[
            NeMoRelayPlugin(),
            OpenAIAgentsPlugin(
                model_params=ModelActivityParameters(
                    start_to_close_timeout=timedelta(minutes=2)
                ),
                model_provider=OpenAIProvider(
                    # Each model call runs through Relay, so Relay's guardrails apply to it and
                    # it is in the trace.
                    openai_client=relay_openai_client(
                        base_url=NIM_BASE_URL,
                        api_key=os.environ["NVIDIA_API_KEY"],
                    ),
                    use_responses=False,
                ),
            ),
        ],
    )
    register_policy()

    worker = Worker(
        client,
        task_queue=TASK_QUEUE,
        workflows=[FleetTriageWorkflow],
        activities=[get_gpu_fleet_status, open_maintenance_ticket],
    )
    # @@@SNIPEND
    print_relay_events()
    print("Worker started. Ctrl+C to exit.")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
