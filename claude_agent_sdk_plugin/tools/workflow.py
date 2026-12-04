from datetime import timedelta
from typing import Any

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ResultMessage,
    create_sdk_mcp_server,
    tool,
)
from temporalio import activity, workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient


@tool(
    "count_letter",
    "Count how often a letter appears in a word",
    {"word": str, "letter": str},
)
async def count_letter(args: dict[str, Any]) -> dict[str, Any]:
    count = args["word"].lower().count(args["letter"].lower())
    return {"content": [{"type": "text", "text": str(count)}]}


# @@@SNIPSTART python-claude-agent-sdk-tools-definitions
@activity.defn
async def fetch_weather(city: str) -> str:
    return f"It is 21 C and sunny in {city}."


@tool("get_weather", "Get the current weather in a city", {"city": str})
async def get_weather(args: dict[str, Any]) -> dict[str, Any]:
    weather = await workflow.execute_activity(
        fetch_weather, args["city"], start_to_close_timeout=timedelta(seconds=30)
    )
    return {"content": [{"type": "text", "text": weather}]}


# @@@SNIPEND


@workflow.defn
class ToolsWorkflow:
    @workflow.run
    async def run(self, prompt: str) -> str:
        return await self.ask(prompt)

    def options(self) -> ClaudeAgentOptions:
        return ClaudeAgentOptions(
            tools=[],
            # @@@SNIPSTART python-claude-agent-sdk-tools-mcp-config
            mcp_servers={
                "demo": create_sdk_mcp_server("demo", tools=[get_weather, count_letter])
            },
            allowed_tools=["mcp__demo__get_weather", "mcp__demo__count_letter"],
            # @@@SNIPEND
            setting_sources=[],
        )

    # @@@SNIPSTART python-claude-agent-sdk-tools-ask
    async def ask(self, prompt: str) -> str:
        """Answer the prompt. The client redoes the turn if Claude Code or its Worker is lost."""
        client = TemporalClaudeSDKClient(self.options())
        async with client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    return message.result or "\n".join(message.errors or [])

        raise RuntimeError("Claude Code ended the turn without a result")

    # @@@SNIPEND
