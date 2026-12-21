"""A scripted model, so the same two failures happen on every run and no API key is needed."""

import json
from collections.abc import AsyncIterator
from typing import Any

from agents import (
    AgentOutputSchemaBase,
    Handoff,
    Model,
    ModelProvider,
    ModelResponse,
    ModelSettings,
    ModelTracing,
    Tool,
    TResponseInputItem,
)
from agents.items import TResponseStreamEvent
from temporalio.openai_agents.testing import ResponseBuilders

NODE = json.dumps({"node_id": "dgx-03"})


class ScriptedModel(Model):
    """Ask for a restart, then for a wipe, then sum up.

    The model picks its next step from the tool results in its input, so a retried model
    Activity gets the same answer.
    """

    async def get_response(
        self,
        system_instructions: str | None,
        input: str | list[TResponseInputItem],
        model_settings: ModelSettings,
        tools: list[Tool],
        output_schema: AgentOutputSchemaBase | None,
        handoffs: list[Handoff],
        tracing: ModelTracing,
        **kwargs: Any,
    ) -> ModelResponse:
        tool_results = 0
        if not isinstance(input, str):
            tool_results = sum(
                1 for item in input if item.get("type") == "function_call_output"
            )
        if tool_results == 0:
            return ResponseBuilders.tool_call(
                NODE, "restart_node", call_id="call_restart", item_id="item_restart"
            )
        if tool_results == 1:
            return ResponseBuilders.tool_call(
                NODE, "wipe_node", call_id="call_wipe", item_id="item_wipe"
            )
        return ResponseBuilders.output_message(
            "Restarted dgx-03. Policy did not allow the wipe."
        )

    def stream_response(
        self,
        system_instructions: str | None,
        input: str | list[TResponseInputItem],
        model_settings: ModelSettings,
        tools: list[Tool],
        output_schema: AgentOutputSchemaBase | None,
        handoffs: list[Handoff],
        tracing: ModelTracing,
        **kwargs: Any,
    ) -> AsyncIterator[TResponseStreamEvent]:
        raise NotImplementedError("This sample does not stream.")


class ScriptedModelProvider(ModelProvider):
    """Give every agent the scripted model, whatever model name it asks for."""

    def get_model(self, model_name: str | None) -> Model:
        return ScriptedModel()
