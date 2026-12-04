from dataclasses import dataclass, field

from claude_agent_sdk import (
    AgentDefinition,
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ToolUseBlock,
)
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient

COORDINATOR = "coordinator"

AGENTS = {
    "researcher": AgentDefinition(
        description="Finds the key facts about a topic.",
        prompt="You are a researcher. Reply with a short list of key facts.",
        tools=["WebSearch", "WebFetch"],
    ),
    "writer": AgentDefinition(
        description="Turns notes into a short, readable briefing.",
        prompt="You are a writer. Turn the notes you are given into a briefing.",
        tools=[],
    ),
}


@dataclass
class Briefing:
    result: str
    messages_by_agent: dict[str, list[str]] = field(default_factory=dict)


@workflow.defn
class MultiAgentWorkflow:
    def __init__(self) -> None:
        self.roles: dict[str, str] = {}
        self.messages_by_agent: dict[str, list[str]] = {}

    @workflow.run
    async def run(self, topic: str) -> Briefing:
        prompt = (
            f"Write a short briefing on this topic: {topic}. Delegate the "
            "research to the researcher, then give the notes to the writer. "
            "Wait for each subagent's result before the next step (pass "
            "run_in_background: false)."
        )
        return await self.ask(prompt)

    def options(self) -> ClaudeAgentOptions:
        return ClaudeAgentOptions(
            agents=AGENTS,
            # A subagent's tools must also be listed here. "Agent" is the delegation
            # tool in this Claude Code version.
            tools=["Agent", "WebSearch", "WebFetch"],
            allowed_tools=["Agent", "WebSearch", "WebFetch"],
            permission_mode="default",
            # Forward the subagents' text, not only their tool calls.
            forward_subagent_text=True,
            setting_sources=[],
        )

    async def ask(self, prompt: str) -> Briefing:
        """Answer the prompt. The client redoes the turn if Claude Code or its Worker is lost."""
        client = TemporalClaudeSDKClient(self.options())
        async with client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, SystemMessage) and message.subtype == "init":
                    # The turn starts over, so record only its messages.
                    self.roles, self.messages_by_agent = {}, {}
                elif isinstance(message, AssistantMessage):
                    self.record(message)
                elif isinstance(message, ResultMessage):
                    return Briefing(message.result or "", self.messages_by_agent)

        raise RuntimeError("Claude Code ended the turn without a result")

    def record(self, message: AssistantMessage) -> None:
        # A subagent's messages carry parent_tool_use_id, the Agent call that
        # started it.
        role = self.roles.get(message.parent_tool_use_id or "", COORDINATOR)
        for block in message.content:
            if isinstance(block, ToolUseBlock) and block.name == "Agent":
                self.roles[block.id] = block.input["subagent_type"]
            elif isinstance(block, TextBlock):
                workflow.logger.info("%s: %s", role, block.text)
                self.messages_by_agent.setdefault(role, []).append(block.text)
