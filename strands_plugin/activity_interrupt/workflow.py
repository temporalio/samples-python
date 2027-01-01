"""Activity interrupt: ``InterruptException`` raised from a Temporal activity.

The plugin's failure converter preserves the ``Interrupt`` payload across the
activity boundary, so a Temporal activity can pause the agent for human input
the same way a hook can.

For this to work, ``StrandsPlugin`` must be attached to the **client** (not
just the worker) so the failure converter is installed on the data converter.
The worker in this sample does exactly that.
"""

from datetime import timedelta

from strands.interrupt import Interrupt, InterruptException
from strands.types.interrupt import InterruptResponseContent
from temporalio import activity, workflow
from temporalio.strands_agents import TemporalAgent
from temporalio.strands_agents.workflow import activity_as_tool

# @@@SNIPSTART python-strands-activity-interrupt-activity
# Holds the reviewer's answer to each request. In a real system, this would be a
# row in a policy database, so that every worker can read it.
_ANSWERS: dict[str, str] = {}


@activity.defn
async def record_answer(request_id: str, answer: str) -> None:
    _ANSWERS[request_id] = answer


@activity.defn
async def delete_thing(name: str) -> str:
    info = activity.info()
    # The run id keeps an answer from being used by another workflow.
    request_id = f"{info.workflow_run_id}:delete:{name}"
    # Each answer belongs to one call, so a later delete asks again, but a retry
    # of this call (same activity id) gets the same answer.
    call_id = f"{request_id}:{info.activity_id}"
    if call_id not in _ANSWERS and request_id in _ANSWERS:
        _ANSWERS[call_id] = _ANSWERS.pop(request_id)
    answer = _ANSWERS.get(call_id)
    if answer is None:
        raise InterruptException(
            Interrupt(
                id=request_id,
                name="approval",
                reason=f"approve delete of protected resource '{name}'?",
            )
        )
    if answer != "approve":
        return f"delete of '{name}' was denied"
    return f"deleted {name}"


# @@@SNIPEND


@workflow.defn
class ActivityInterruptWorkflow:
    def __init__(self) -> None:
        self.agent = TemporalAgent(
            start_to_close_timeout=timedelta(seconds=60),
            tools=[
                activity_as_tool(
                    delete_thing,
                    start_to_close_timeout=timedelta(seconds=30),
                ),
            ],
        )
        self._approval: str | None = None
        self._pending_reason: str | None = None

    @workflow.signal
    def approve(self, response: str) -> None:
        self._approval = response

    @workflow.query
    def pending_approval(self) -> str | None:
        return self._pending_reason

    @workflow.run
    async def run(self, prompt: str) -> str:
        result = await self.agent.invoke_async(prompt)
        while result.stop_reason == "interrupt":
            interrupts = list(result.interrupts or [])
            self._pending_reason = interrupts[0].reason if interrupts else None
            await workflow.wait_condition(lambda: self._approval is not None)
            response = self._approval
            self._approval = None
            self._pending_reason = None
            # The activity can't see the interrupt response, so save the answer
            # where it can read it before the agent calls the tool again.
            for i in interrupts:
                await workflow.execute_activity(
                    record_answer,
                    args=[i.id, response],
                    start_to_close_timeout=timedelta(seconds=30),
                )
            responses: list[InterruptResponseContent] = [
                {"interruptResponse": {"interruptId": i.id, "response": response}}
                for i in interrupts
            ]
            result = await self.agent.invoke_async(responses)
        return str(result)
