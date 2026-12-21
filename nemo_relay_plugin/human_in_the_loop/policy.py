"""The NeMo Relay policy of this sample: a person must approve a P0 ticket."""

from typing import Any

from nemo_relay import guardrails
from temporalio.nemo_relay import requires_temporal_approval

POLICY = "p0-tickets-need-approval"


# @@@SNIPSTART python-nemo-relay-human-in-the-loop-policy
def needs_approval(tool_name: str, args: dict[str, Any]) -> bool:
    return tool_name == "open_maintenance_ticket" and args.get("priority") == "P0"


def register_policy() -> None:
    """Register the guardrail with Relay. A Worker does this once, before it runs."""
    guardrails.register_tool_conditional_execution(
        POLICY,
        10,
        # The guardrail rejects the call until the Workflow that owns it has recorded a
        # person's approval of that one tool call.
        requires_temporal_approval(
            needs_approval,
            reason="A P0 ticket takes the node out of service, so a person must approve it",
        ),
    )


# @@@SNIPEND


def deregister_policy() -> None:
    guardrails.deregister_tool_conditional_execution(POLICY)
