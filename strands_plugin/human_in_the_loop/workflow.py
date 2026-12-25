"""Hook-based human-in-the-loop: pause on ``BeforeToolCallEvent.interrupt()``.

A hook gates the ``delete_file`` tool behind human approval. The agent stops
with ``stop_reason == "interrupt"``; the workflow waits for a signal answering
each interrupt by id, then resumes the agent with the responses.
"""

from dataclasses import dataclass
from datetime import timedelta

from strands import tool
from strands.hooks import HookProvider, HookRegistry
from strands.hooks.events import BeforeToolCallEvent
from strands.types.interrupt import InterruptResponseContent
from temporalio import workflow
from temporalio.strands_agents import TemporalAgent


@tool
def delete_file(path: str) -> str:
    return f"deleted {path}"


# @@@SNIPSTART python-strands-human-in-the-loop-hook
class ApprovalHook(HookProvider):
    def register_hooks(self, registry: HookRegistry, **kwargs: object) -> None:
        registry.add_callback(BeforeToolCallEvent, self._gate)

    def _gate(self, event: BeforeToolCallEvent) -> None:
        if event.tool_use["name"] != "delete_file":
            return
        approval = event.interrupt(
            "approval",
            reason=f"approve delete of {event.tool_use['input']['path']}?",
        )
        if approval != "approve":
            event.cancel_tool = "denied"


# @@@SNIPEND


# @@@SNIPSTART python-strands-human-in-the-loop-workflow
@dataclass
class ApprovalRequest:
    interrupt_id: str
    reason: str


@dataclass
class Decision:
    interrupt_id: str
    response: str


@workflow.defn
class HumanInTheLoopWorkflow:
    def __init__(self) -> None:
        self.agent = TemporalAgent(
            start_to_close_timeout=timedelta(seconds=60),
            tools=[delete_file],
            hooks=[ApprovalHook()],
        )
        self._pending: dict[str, ApprovalRequest] = {}
        self._responses: dict[str, str] = {}

    @workflow.signal
    def approve(self, decision: Decision) -> None:
        # Only answer a request that is waiting, so an early or repeated signal
        # can't approve a later tool call.
        if decision.interrupt_id in self._pending:
            self._responses.setdefault(decision.interrupt_id, decision.response)

    @workflow.query
    def pending_approvals(self) -> list[ApprovalRequest]:
        return [
            r for r in self._pending.values() if r.interrupt_id not in self._responses
        ]

    @workflow.run
    async def run(self, prompt: str) -> str:
        result = await self.agent.invoke_async(prompt)
        while result.stop_reason == "interrupt":
            interrupts = list(result.interrupts or [])
            self._pending = {i.id: ApprovalRequest(i.id, i.reason) for i in interrupts}
            await workflow.wait_condition(
                lambda: len(self._responses) == len(self._pending)
            )
            responses: list[InterruptResponseContent] = [
                {
                    "interruptResponse": {
                        "interruptId": i.id,
                        "response": self._responses[i.id],
                    }
                }
                for i in interrupts
            ]
            self._pending, self._responses = {}, {}
            result = await self.agent.invoke_async(responses)
        return str(result)


# @@@SNIPEND
