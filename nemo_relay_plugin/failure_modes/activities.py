"""Two tools that do not go well: one fails once, and policy never allows the other."""

from temporalio import activity


# @@@SNIPSTART python-nemo-relay-failure-modes-activities
@activity.defn
async def restart_node(node_id: str) -> str:
    """Restart a node."""
    attempt = activity.info().attempt
    if attempt == 1:
        # The first attempt fails. Temporal retries the Activity.
        raise RuntimeError(f"{node_id} did not answer")
    return f"restarted {node_id} on attempt {attempt}"


@activity.defn
async def wipe_node(node_id: str) -> str:
    """Erase the disks of a node."""
    # A Relay guardrail blocks this tool, so the Activity's own code never runs.
    return f"wiped {node_id}"


# @@@SNIPEND
