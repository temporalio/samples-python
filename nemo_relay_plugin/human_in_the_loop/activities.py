"""The tools of the GPU fleet triage agent. Each one is a Temporal Activity."""

from dataclasses import dataclass
from typing import Literal

from temporalio import activity


@dataclass
class GpuNode:
    node_id: str
    temperature_c: int
    status: str


@activity.defn
async def get_gpu_fleet_status() -> list[GpuNode]:
    """Return the current status of every node in the GPU fleet."""
    return [
        GpuNode("dgx-01", 61, "healthy"),
        GpuNode("dgx-03", 96, "thermal-throttling"),
    ]


@activity.defn
async def open_maintenance_ticket(
    node_id: str, reason: str, priority: Literal["P0", "P1", "P2"]
) -> str:
    """Open a maintenance ticket for a node and return the ticket ID.

    A P0 ticket takes the node out of service.
    """
    ticket_id = f"TCK-{node_id.upper()}-{activity.info().activity_id}"
    activity.logger.info("Opened %s (%s): %s", ticket_id, priority, reason)
    return ticket_id
