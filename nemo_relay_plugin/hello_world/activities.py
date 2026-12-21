"""Activities that record their work with NeMo Relay."""

from dataclasses import dataclass
from typing import Any

import nemo_relay
from nemo_relay import scope, tools
from temporalio import activity


@dataclass
class Reading:
    node_id: str
    celsius: int
    trace_id: str


@dataclass
class Summary:
    text: str
    trace_id: str


def current_trace_id() -> str:
    """Return the ID of the Relay trace that this Activity reports to."""
    return nemo_relay.capture_traceparent().split("-")[1]


async def _read_sensor(args: Any) -> nemo_relay.ToolExecutionResult:
    # A stand-in for a real sensor.
    return nemo_relay.ToolExecutionResult({"node_id": args["node_id"], "celsius": 93})


# @@@SNIPSTART python-nemo-relay-hello-world-activities
@activity.defn
async def read_temperature(node_id: str) -> Reading:
    # A Relay-managed tool call. Relay records it under the scope of this Activity.
    reading: Any = await tools.execute(
        "read_sensor", {"node_id": node_id}, _read_sensor
    )
    return Reading(node_id, reading.result["celsius"], current_trace_id())


@activity.defn
async def write_summary(reading: Reading) -> Summary:
    text = f"{reading.node_id} is at {reading.celsius} C"
    scope.event("summary_written", data={"node_id": reading.node_id})
    return Summary(text, current_trace_id())


# @@@SNIPEND
