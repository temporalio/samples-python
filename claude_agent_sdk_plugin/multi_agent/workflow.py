from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, ResultMessage
from temporalio import workflow
from temporalio.claude_agent_sdk import TemporalClaudeSDKClient
from temporalio.exceptions import ApplicationError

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


@workflow.defn
class MultiAgentWorkflow:
    @workflow.run
    async def run(self, topic: str) -> str:
        prompt = (
            f"Write a short briefing on this topic: {topic}. Delegate the "
            "research to the researcher, then give the notes to the writer. "
            "Wait for each subagent's result before the next step (pass "
            "run_in_background: false)."
        )
        return await self.ask(prompt)

    async def ask(self, prompt: str) -> str:
        """Answer the prompt."""
        options = ClaudeAgentOptions(
            agents=AGENTS,
            # A subagent's tools must also be listed here. "Agent" is the delegation
            # tool in this Claude Code version.
            tools=["Agent", "WebSearch", "WebFetch"],
            allowed_tools=["Agent", "WebSearch", "WebFetch"],
            permission_mode="default",
            setting_sources=[],
        )

        client = TemporalClaudeSDKClient(options)
        async with client:
            await client.query(prompt)

            async for message in client.receive_response():
                if isinstance(message, ResultMessage):
                    if message.is_error:
                        reason = message.result or "; ".join(message.errors or [])
                        raise ApplicationError(f"Claude Code failed: {reason}")

                    return message.result or ""

        raise RuntimeError("Claude Code ended the turn without a result")
