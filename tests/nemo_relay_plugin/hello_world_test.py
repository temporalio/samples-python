import uuid

from temporalio.client import Client
from temporalio.nemo_relay import NeMoRelayPlugin
from temporalio.worker import Worker

from nemo_relay_plugin.hello_world.activities import read_temperature, write_summary
from nemo_relay_plugin.hello_world.workflow import HelloWorldWorkflow


async def test_both_activities_report_to_one_relay_trace(client: Client) -> None:
    config = client.config()
    config["plugins"] = [NeMoRelayPlugin()]
    plugged = Client(**config)
    task_queue = f"nemo-relay-hello-world-test-{uuid.uuid4()}"

    async with Worker(
        plugged,
        task_queue=task_queue,
        workflows=[HelloWorldWorkflow],
        activities=[read_temperature, write_summary],
    ):
        handle = await plugged.start_workflow(
            HelloWorldWorkflow.run,
            "dgx-03",
            id=f"nemo-relay-hello-world-{uuid.uuid4()}",
            task_queue=task_queue,
        )
        result = await handle.result()

    assert result.summary == "dgx-03 is at 93 C"
    # The trace ID is the Workflow's first Run ID without the dashes.
    assert handle.first_execution_run_id
    run_trace_id = handle.first_execution_run_id.replace("-", "")
    assert result.trace_ids == [run_trace_id, run_trace_id]
