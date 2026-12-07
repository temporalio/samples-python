"""A GPU fleet triage agent whose P0 tickets wait for a person's approval."""

from dataclasses import dataclass
from datetime import timedelta

from agents import Agent, Runner
from temporalio import workflow
from temporalio.nemo_relay.workflow import governed_activity_as_tool
from temporalio.openai_agents.workflow import activity_as_tool

with workflow.unsafe.imports_passed_through():
    from nemo_relay_plugin.human_in_the_loop.activities import (
        get_gpu_fleet_status,
        open_maintenance_ticket,
    )

TASK_QUEUE = "nemo-relay-human-in-the-loop"

INSTRUCTIONS = (
    "You triage a GPU fleet. Check the fleet status first. For every node that is not healthy, "
    "open exactly one maintenance ticket and say why. Use priority P0 when the node is "
    "thermal throttling. If a ticket is denied, do not try again: say so in your summary. "
    "Finish with a short summary that names each ticket you opened."
)


@dataclass
class TriageRequest:
    prompt: str
    model: str


# @@@SNIPSTART python-nemo-relay-human-in-the-loop-workflow
@workflow.defn
class FleetTriageWorkflow:
    @workflow.run
    async def run(self, request: TriageRequest) -> str:
        agent = Agent(
            name="GPU fleet triage",
            model=request.model,
            instructions=INSTRUCTIONS,
            tools=[
                activity_as_tool(
                    get_gpu_fleet_status,
                    start_to_close_timeout=timedelta(seconds=10),
                ),
                # A governed tool runs through Relay's guardrails. When a guardrail asks for an
                # approval, the Workflow waits for the approve_tool Update, for up to a day here.
                governed_activity_as_tool(
                    open_maintenance_ticket,
                    start_to_close_timeout=timedelta(seconds=10),
                    approval_timeout=timedelta(days=1),
                ),
            ],
        )
        result = await Runner.run(agent, request.prompt)
        return str(result.final_output)


# @@@SNIPEND
