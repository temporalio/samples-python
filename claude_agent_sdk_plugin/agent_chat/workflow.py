from dataclasses import dataclass

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError


@dataclass
class ChatInput:
    session_id: str | None = None
    turns_per_run: int = 3


@workflow.defn
class ChatWorkflow:
    @workflow.init
    def __init__(self, input: ChatInput) -> None:
        self.session_id = input.session_id
        self.turns_per_run = input.turns_per_run
        self.turns = 0
        self.ended = False
        self.client = TemporalClaudeSDKClient(
            ClaudeAgentOptions(setting_sources=[], resume=input.session_id)
        )
        self.connected = False

    @workflow.run
    async def run(self, input: ChatInput) -> None:
        await workflow.wait_condition(self.run_is_done)
        await self.client.disconnect()

        if self.ended:
            return

        workflow.continue_as_new(ChatInput(self.session_id, self.turns_per_run))

    @workflow.update
    async def send_message(self, message: str) -> str:
        """Answer the message in the session."""
        self.turns += 1

        if not self.connected:
            await self.client.connect()
            self.connected = True

        await self.client.query(message)

        async for response in self.client.receive_response():
            if isinstance(response, ResultMessage):
                self.session_id = response.session_id

                if response.is_error:
                    reason = response.result or "; ".join(response.errors or [])
                    raise ApplicationError(f"Claude Code failed: {reason}")

                return response.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")

    @workflow.signal
    def end_conversation(self) -> None:
        self.ended = True

    def run_is_done(self) -> bool:
        """The chat ended or this run is full, and every message has its reply."""
        return (self.ended or self.run_is_full()) and workflow.all_handlers_finished()

    def run_is_full(self) -> bool:
        return (
            self.turns >= self.turns_per_run
            or workflow.info().is_continue_as_new_suggested()
        )
