"""Hello world for the NeMo Relay plugin: two Activities, one Relay trace."""

from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from nemo_relay_plugin.hello_world.activities import (
        read_temperature,
        write_summary,
    )


@dataclass
class HelloWorldResult:
    summary: str
    # The ID of the Relay trace each Activity reported to.
    trace_ids: list[str]


# @@@SNIPSTART python-nemo-relay-hello-world-workflow
@workflow.defn
class HelloWorldWorkflow:
    @workflow.run
    async def run(self, node_id: str) -> HelloWorldResult:
        # Nothing here is about Relay. The plugin sends Relay's context with each Activity.
        reading = await workflow.execute_activity(
            read_temperature,
            node_id,
            start_to_close_timeout=timedelta(seconds=10),
        )
        summary = await workflow.execute_activity(
            write_summary,
            reading,
            start_to_close_timeout=timedelta(seconds=10),
        )
        return HelloWorldResult(summary.text, [reading.trace_id, summary.trace_id])


# @@@SNIPEND
