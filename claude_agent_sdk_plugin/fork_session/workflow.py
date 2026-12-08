import asyncio
from dataclasses import dataclass

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ResultMessage,
)
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError


@dataclass
class Branch:
    session_id: str
    prompt: str
    answer: str


@workflow.defn
class ForkSessionWorkflow:
    @workflow.run
    async def run(self, prompt: str, follow_ups: list[str]) -> list[Branch]:
        """Answer the prompt, then each follow-up in a fork of that conversation."""
        base = await self.ask(prompt)

        # Each fork starts from the base conversation and leaves it as it was.
        return list(
            await asyncio.gather(
                *(self.ask(follow_up, base.session_id) for follow_up in follow_ups)
            )
        )

    async def ask(self, prompt: str, fork_from: str | None = None) -> Branch:
        """Answer the prompt, in a fork of fork_from if given."""
        options = ClaudeAgentOptions(
            setting_sources=[],
            resume=fork_from,
            fork_session=fork_from is not None,
        )

        client = TemporalClaudeSDKClient(options)
        async with client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.is_error:
                        reason = message.result or "; ".join(message.errors or [])
                        raise ApplicationError(f"Claude Code failed: {reason}")

                    return Branch(message.session_id, prompt, message.result or "")

        raise RuntimeError("Claude Code ended the turn without a result")
