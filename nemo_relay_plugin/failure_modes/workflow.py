"""An agent whose two tool calls fail in two different ways."""

from datetime import timedelta

from agents import Agent, Runner
from temporalio import workflow
from temporalio.nemo_relay.workflow import governed_activity_as_tool

with workflow.unsafe.imports_passed_through():
    from nemo_relay_plugin.failure_modes.activities import restart_node, wipe_node

TASK_QUEUE = "nemo-relay-failure-modes"


@workflow.defn
class FailureModesWorkflow:
    @workflow.run
    async def run(self, prompt: str) -> str:
        agent = Agent(
            name="Node operator",
            instructions="Restart the node, then wipe it. Say what happened.",
            tools=[
                # Both tools run through Relay's guardrails, in the same trace as the model
                # calls. Temporal retries a tool that fails, as it retries any Activity.
                governed_activity_as_tool(
                    restart_node, start_to_close_timeout=timedelta(seconds=10)
                ),
                governed_activity_as_tool(
                    wipe_node, start_to_close_timeout=timedelta(seconds=10)
                ),
            ],
        )
        result = await Runner.run(agent, prompt)
        return str(result.final_output)
