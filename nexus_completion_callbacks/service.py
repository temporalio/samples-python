"""Nexus service definitions shared by the caller and handler."""

from dataclasses import dataclass

import nexusrpc
from temporalio.nexus import notifications


@dataclass
class GreetingInput:
    name: str


@dataclass
class GreetingOutput:
    message: str


@nexusrpc.service
class GreetingService:
    greet: nexusrpc.Operation[GreetingInput, GreetingOutput]


@dataclass
class CallbackContext:
    """Source context the caller attaches to the completion callback."""

    operation_id: str


@nexusrpc.service
class GreetingCompletionService:
    on_complete: nexusrpc.Operation[
        notifications.OnCompleteRequest[GreetingOutput, CallbackContext],
        notifications.OnCompleteResponse,
    ]
