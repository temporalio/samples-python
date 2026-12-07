"""The NeMo Relay policy of this sample: nobody may wipe a node."""

from typing import Any

from nemo_relay import guardrails

POLICY = "never-wipe-a-node"


# @@@SNIPSTART python-nemo-relay-failure-modes-policy
def never_wipe(tool_name: str, args: Any) -> str | None:
    """Reject every call of wipe_node. Relay runs a tool when no guardrail returns a reason."""
    if tool_name == "wipe_node":
        return f"wiping {args.get('node_id', 'a node')} is never allowed"
    return None


def register_policy() -> None:
    # No approval changes what this guardrail answers, so nobody is asked for one.
    guardrails.register_tool_conditional_execution(POLICY, 5, never_wipe)


# @@@SNIPEND


def deregister_policy() -> None:
    guardrails.deregister_tool_conditional_execution(POLICY)
