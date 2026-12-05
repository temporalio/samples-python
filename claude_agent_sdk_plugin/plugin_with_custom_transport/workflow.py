from claude_agent_sdk import (
    ClaudeAgentOptions,
    ResultMessage,
)
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError

# Where the Worker's connector puts the plugin, in Claude Code's sandbox. The
# path is recorded in history, as part of the connect Activity's input.
PLUGIN_DIR = "/home/agent/plugins/haiku-writer"

# Claude Code names plugin MCP tools mcp__plugin_<plugin>_<server>__<tool>.
COUNT_SYLLABLES = "mcp__plugin_haiku-writer_syllables__count_syllables"


@workflow.defn
class PluginWithCustomTransportWorkflow:
    @workflow.run
    async def run(self, prompt: str) -> str:
        return await self.ask(prompt)

    async def ask(self, prompt: str) -> str:
        """Answer the prompt."""
        options = ClaudeAgentOptions(
            plugins=[{"type": "local", "path": PLUGIN_DIR}],
            # Limit Claude Code's built-in tools to just Skill.
            tools=["Skill"],
            # Claude Code runs skills without asking, but MCP tools need allowing.
            allowed_tools=[COUNT_SYLLABLES],
            setting_sources=[],
        )

        client = TemporalClaudeSDKClient(options)
        async with client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.is_error:
                        raise ApplicationError(message.result or "")

                    return message.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")
