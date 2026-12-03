"""A three-node LangGraph agent whose nodes record their work with NeMo Relay.

`plan` and `answer` run on the Workflow's Task Queue. `research` runs on a second Task Queue, the
way a tool or GPU step would. Each node calls a model through Relay's managed pipeline and reports
the ID of the Relay trace it wrote to. The model and the search tool are stand-ins, so the sample
needs no API key.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from langgraph.graph import END, START, StateGraph
from temporalio import workflow
from temporalio.langgraph import graph as temporal_graph
from typing_extensions import TypedDict

with workflow.unsafe.imports_passed_through():
    import nemo_relay
    from nemo_relay import ScopeType, llm, scope, tools

GRAPH = "research-agent"
TASK_QUEUE = "nemo-relay-langgraph-agent"
TOOLS_TASK_QUEUE = "nemo-relay-langgraph-agent-tools"
MODEL = "stand-in-model"


class State(TypedDict, total=False):
    question: str
    plan: str
    findings: list[str]
    answer: str
    # The ID of the Relay trace each node reported to, in the order the nodes ran.
    trace_ids: list[str]


async def _stand_in_model(request: nemo_relay.LLMRequest) -> dict[str, Any]:
    """Answer like an OpenAI-compatible chat completion endpoint: repeat the prompt's first line."""
    content: Any = request.content
    prompt = content["messages"][-1]["content"]
    reply = f"[stand-in model] {prompt.splitlines()[0]}"
    message = {"role": "assistant", "content": reply}
    return {
        "model": content["model"],
        "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
    }


async def _call_model(prompt: str) -> str:
    request = nemo_relay.LLMRequest(
        {}, {"model": MODEL, "messages": [{"role": "user", "content": prompt}]}
    )
    # A Relay-managed model call: Relay's guardrails apply, and the call is in the trace.
    response: Any = await llm.execute(
        "stand-in", request, _stand_in_model, model_name=MODEL
    )
    return str(response["choices"][0]["message"]["content"])


async def _search(args: Any) -> nemo_relay.ToolExecutionResult:
    return nemo_relay.ToolExecutionResult(
        {"hits": [f"a document about {args['query']}"]}
    )


def _trace_ids(state: State) -> list[str]:
    """Add the ID of the Relay trace that the current node reports to."""
    trace_id = nemo_relay.capture_traceparent().split("-")[1]
    return [*state.get("trace_ids", []), trace_id]


# @@@SNIPSTART python-nemo-relay-langgraph-agent-nodes
async def plan(state: State) -> State:
    with scope.scope("plan", ScopeType.Function):
        text = await _call_model(f"Plan how to answer: {state['question']}")
        return {"plan": text, "trace_ids": _trace_ids(state)}


async def research(state: State) -> State:
    with scope.scope("research", ScopeType.Function):
        found: Any = await tools.execute(
            "search", {"query": state["question"]}, _search
        )
        summary = await _call_model(
            "\n".join([f"Summarize: {state['question']}", *found.result["hits"]])
        )
        return {"findings": [summary], "trace_ids": _trace_ids(state)}


async def answer(state: State) -> State:
    with scope.scope("answer", ScopeType.Function):
        text = await _call_model(
            "\n".join([f"Answer: {state['question']}", *state["findings"]])
        )
        return {"answer": text, "trace_ids": _trace_ids(state)}


# @@@SNIPEND


# @@@SNIPSTART python-nemo-relay-langgraph-agent-graph
def build_graph(tools_task_queue: str = TOOLS_TASK_QUEUE) -> StateGraph:
    in_activity = {
        "execute_in": "activity",
        "start_to_close_timeout": timedelta(seconds=30),
    }
    g = StateGraph(State)
    g.add_node("plan", plan, metadata=in_activity)
    # Another Task Queue. Only the Temporal header links this node to the other two.
    g.add_node(
        "research", research, metadata={**in_activity, "task_queue": tools_task_queue}
    )
    g.add_node("answer", answer, metadata=in_activity)
    g.add_edge(START, "plan")
    g.add_edge("plan", "research")
    g.add_edge("research", "answer")
    g.add_edge("answer", END)
    return g


# @@@SNIPEND


@dataclass
class ResearchResult:
    answer: str
    trace_ids: list[str]


@workflow.defn
class ResearchAgentWorkflow:
    @workflow.run
    async def run(self, question: str) -> ResearchResult:
        # Graph state holds the question and the notes. It does not hold Relay's context.
        state = await temporal_graph(GRAPH).compile().ainvoke({"question": question})
        return ResearchResult(state["answer"], state["trace_ids"])
