import uuid

from temporalio.client import Client, Plugin
from temporalio.langgraph import LangGraphPlugin
from temporalio.nemo_relay import NeMoRelayPlugin
from temporalio.worker import Worker

from nemo_relay_plugin.langgraph_agent.workflow import (
    GRAPH,
    ResearchAgentWorkflow,
    ResearchResult,
    build_graph,
)


async def run_agent(
    client: Client, *, with_relay_plugin: bool
) -> tuple[ResearchResult, str]:
    """Run the agent with its research node on a second Task Queue."""
    task_queue = f"nemo-relay-langgraph-agent-test-{uuid.uuid4()}"
    tools_task_queue = f"{task_queue}-tools"
    plugins: list[Plugin] = [
        LangGraphPlugin(graphs={GRAPH: build_graph(tools_task_queue)})
    ]
    if with_relay_plugin:
        # As in run_worker.py: NeMoRelayPlugin goes before LangGraphPlugin.
        plugins.insert(0, NeMoRelayPlugin(agent_activities=True))
    config = client.config()
    config["plugins"] = plugins
    plugged = Client(**config)

    async with (
        Worker(plugged, task_queue=task_queue, workflows=[ResearchAgentWorkflow]),
        Worker(plugged, task_queue=tools_task_queue),
    ):
        handle = await plugged.start_workflow(
            ResearchAgentWorkflow.run,
            "Why does a GPU throttle?",
            id=f"nemo-relay-langgraph-agent-{uuid.uuid4()}",
            task_queue=task_queue,
        )
        result = await handle.result()
    assert handle.first_execution_run_id
    return result, handle.first_execution_run_id


async def test_with_the_plugin_three_nodes_report_to_one_trace(client: Client) -> None:
    result, run_id = await run_agent(client, with_relay_plugin=True)

    assert result.answer == "[stand-in model] Answer: Why does a GPU throttle?"
    # Two Task Queues, three Activities, and one trace: the Run ID without the dashes.
    assert result.trace_ids == [run_id.replace("-", "")] * 3


async def test_without_the_plugin_each_node_starts_its_own_trace(
    client: Client,
) -> None:
    result, run_id = await run_agent(client, with_relay_plugin=False)

    assert len(result.trace_ids) == 3
    assert len(set(result.trace_ids)) == 3
    assert run_id.replace("-", "") not in result.trace_ids
