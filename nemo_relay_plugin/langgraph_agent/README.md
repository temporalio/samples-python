# LangGraph agent

A LangGraph agent with three nodes: `plan`, `research` and `answer`. Temporal's LangGraph plugin runs each node as an Activity, and `research` runs on a second Task Queue, the way a tool or GPU step would. Each node calls a model through Relay and reports the ID of the Relay trace it wrote to. Without `NeMoRelayPlugin` the three nodes write to three traces. With it they write to one. The model and the search tool are stand-ins, so the sample needs no API key.

## What this sample demonstrates

- `NeMoRelayPlugin` before `LangGraphPlugin` on the Client, with no change to graph state or node code
- `agent_activities=True`, which gives each node's Activity a Relay `Agent` scope
- One trace across two Task Queues and two Workers
- The `--without-relay-plugin` flag, which runs the same graph without the plugin

## Running the sample

Prerequisites: `uv sync --group nemo-relay` and a running Temporal dev server (`temporal server start-dev`).

```bash
# Terminal 1
uv run nemo_relay_plugin/langgraph_agent/run_worker.py

# Terminal 2
uv run nemo_relay_plugin/langgraph_agent/run_workflow.py
```

The starter prints the answer, the Run ID and the traces that the three nodes reported to. There is one, and its ID is the Run ID without the dashes:

```
Result: [stand-in model] Answer: Why does a GPU throttle when it gets hot?
Workflow Run ID: 01a23d36-22ea-79a4-873b-5908a31b75c3
3 nodes, 1 Relay trace(s):
  01a23d3622ea79a4873b5908a31b75c3
```

To see the run without the plugin, stop the Workers, start them with the flag and run the starter again:

```bash
uv run nemo_relay_plugin/langgraph_agent/run_worker.py --without-relay-plugin
```

Now every node starts a trace of its own, and none of them is the Run ID:

```
Workflow Run ID: 01a23d36-5f7c-75c0-9115-ebc16700f1dc
3 nodes, 3 Relay trace(s):
  01a23d365f897ef28c7b96d7ebc35bcf
  01a23d365f8e7a508ea57a27a008d49a
  01a23d365f927102adb5c06582c8ad10
```

## Files

| File | Description |
|------|-------------|
| `workflow.py` | The three nodes, the graph and `ResearchAgentWorkflow` |
| `run_worker.py` | Puts `NeMoRelayPlugin` and `LangGraphPlugin` on the Client, starts one Worker per Task Queue |
| `run_workflow.py` | Starts the Workflow, prints the answer and the trace IDs |
