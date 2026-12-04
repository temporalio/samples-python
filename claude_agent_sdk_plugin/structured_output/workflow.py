from typing import Literal

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ResultMessage,
)
from pydantic import BaseModel, Field
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError


class SupportTicket(BaseModel):
    category: Literal["billing", "bug", "feature_request"]
    priority: int = Field(ge=1, le=5)
    summary: str


@workflow.defn
class TriageTicketWorkflow:
    @workflow.run
    async def run(self, text: str) -> SupportTicket:
        prompt = f"Triage this customer message:\n{text}"
        return await self.ask(prompt)

    def options(self) -> ClaudeAgentOptions:
        return ClaudeAgentOptions(
            output_format={
                "type": "json_schema",
                "schema": SupportTicket.model_json_schema(),
            },
            setting_sources=[],
        )

    async def ask(self, prompt: str) -> SupportTicket:
        """Answer the prompt. The client redoes the turn if Claude Code or its Worker is lost."""
        # @@@SNIPSTART python-claude-agent-sdk-structured-output-transport
        client = TemporalClaudeSDKClient(self.options())
        async with client:
            await client.query(prompt)
            # @@@SNIPEND

            async for message in client.receive_response():
                if (
                    isinstance(message, ResultMessage)
                    and message.structured_output is not None
                ):
                    return SupportTicket.model_validate(message.structured_output)

        raise ApplicationError(
            "Claude Code returned no structured output", non_retryable=True
        )
