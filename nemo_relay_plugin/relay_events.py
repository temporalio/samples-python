"""Print NeMo Relay events, so a sample's Worker shows what Relay records."""

from typing import Any

from nemo_relay import subscribers


def _print_event(event: Any) -> None:
    fields = event.to_dict()
    if fields["kind"] == "mark":
        kind = "mark"
    else:
        kind = f"{fields['category']} {fields['scope_category']}"
    root = fields["propagation_root_uuid"]
    print(f"[relay] {kind:<15} {fields['name']:<42} trace root {root}")


def print_relay_events() -> None:
    """Register a Relay subscriber that prints every event this process emits."""
    subscribers.register("samples-console", _print_event)
