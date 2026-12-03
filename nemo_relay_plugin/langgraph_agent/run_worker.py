"""Workers for the LangGraph agent sample: one per Task Queue.

Pass --without-relay-plugin to see the problem that the plugin solves: every node then starts a
Relay trace of its own.
"""

import argparse
import asyncio
import os

from temporalio.client import Client
from temporalio.langgraph import LangGraphPlugin
from temporalio.nemo_relay import NeMoRelayPlugin
from temporalio.worker import Worker

from nemo_relay_plugin.langgraph_agent.workflow import (
    GRAPH,
    TASK_QUEUE,
    TOOLS_TASK_QUEUE,
    ResearchAgentWorkflow,
    build_graph,
)
from nemo_relay_plugin.relay_events import print_relay_events


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-relay-plugin", action="store_true")
    args = parser.parse_args()

    if args.without_relay_plugin:
        client = await Client.connect(
            os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"),
            plugins=[LangGraphPlugin(graphs={GRAPH: build_graph()})],
        )
    else:
        # @@@SNIPSTART python-nemo-relay-langgraph-agent-worker
        client = await Client.connect(
            os.environ.get("TEMPORAL_ADDRESS", "localhost:7233"),
            plugins=[
                # NeMoRelayPlugin goes before LangGraphPlugin. agent_activities=True gives each
                # node's Activity a Relay Agent scope, the type that Relay's own LangGraph
                # integration gives a node.
                NeMoRelayPlugin(agent_activities=True),
                LangGraphPlugin(graphs={GRAPH: build_graph()}),
            ],
        )
        # @@@SNIPEND
    print_relay_events()

    # The research node runs on the second Task Queue.
    agent_worker = Worker(
        client, task_queue=TASK_QUEUE, workflows=[ResearchAgentWorkflow]
    )
    tools_worker = Worker(client, task_queue=TOOLS_TASK_QUEUE)
    print("Workers started. Ctrl+C to exit.")
    await asyncio.gather(agent_worker.run(), tools_worker.run())


if __name__ == "__main__":
    asyncio.run(main())
