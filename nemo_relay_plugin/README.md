# NeMo Relay plugin samples

These samples show the [Temporal plugin for NVIDIA NeMo Relay](https://github.com/temporalio/ai-integrations/tree/main/python/nemo_relay). [NeMo Relay](https://github.com/NVIDIA/NeMo-Relay) records every model call and tool call that an agent makes, and applies guardrails to those calls. On Temporal each step of an agent runs as an Activity, often in another process, so Relay records every step as a trace of its own. `NeMoRelayPlugin` tells each Activity which Workflow run it belongs to. The run then shows up as one Relay trace, and the trace ID is the Workflow's first Run ID without the dashes. With the OpenAI Agents SDK, a tool call that a Relay guardrail blocks can also wait for a person's approval. The docs page is [NVIDIA NeMo Relay](https://docs.temporal.io/develop/python/integrations/nemo-relay).

> **Pre-release.** The `temporalio-nemo-relay` package and its interfaces may change before General Availability.

`NeMoRelayPlugin` goes on the Client, before the agent framework's plugin. Workers built from that Client inherit it.

## Samples

| Sample | Description |
|--------|-------------|
| [hello_world](hello_world) | Two Activities that record their work with Relay, and one Relay trace for the Workflow run. Start here. |
| [langgraph_agent](langgraph_agent) | A LangGraph agent whose three nodes run as Activities on two Task Queues: one trace with the plugin, three without it. |
| [human_in_the_loop](human_in_the_loop) | An OpenAI Agents SDK agent on NVIDIA NIM. A Relay guardrail asks for a person's approval before a tool runs, and the Workflow waits for the decision. |
| [failure_modes](failure_modes) | A tool that fails once and is retried, and a tool that a guardrail blocks, with what Relay and Event History record for each. |

## Prerequisites

1. Python 3.11 or later on Linux, Windows or Apple silicon macOS. NeMo Relay publishes no wheel for Intel macOS, so there the `nemo-relay` dependency group leaves the plugin out and the tests are not collected.

2. Install the dependencies from the repository root:

   ```bash
   uv sync --group nemo-relay
   ```

   This installs `temporalio-nemo-relay` with its `openai-agents` extra, `temporalio-langgraph` and `langgraph`.

3. A local Temporal Service from the [Temporal CLI](https://docs.temporal.io/cli):

   ```bash
   temporal server start-dev
   ```

4. For `human_in_the_loop` only, an NVIDIA API key from [build.nvidia.com](https://build.nvidia.com/):

   ```bash
   export NVIDIA_API_KEY=...
   ```

   The other three samples use stand-in models and need no key.

## Running a sample

Each sample has two scripts. Start the Worker first, then the starter in a second terminal, both from the repository root:

```bash
# Terminal 1: start the Worker
uv run nemo_relay_plugin/<sample>/run_worker.py

# Terminal 2: start the Workflow
uv run nemo_relay_plugin/<sample>/run_workflow.py
```

Each Worker prints the Relay events it emits. A line names the event and ends with the root of the event's trace, which is the Workflow's first Run ID:

```
[relay] function start  RunActivity:read_temperature               trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
[relay] tool start      read_sensor                                trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
```

The lines come from the Relay subscriber in [`relay_events.py`](relay_events.py). To send the events to a backend instead, give `NeMoRelayPlugin` a Relay plugin configuration with `plugins_toml` or `plugin_config`. The plugin then runs Relay's exporters while a Worker runs.

## Tests

The tests run every sample against a local dev server, with stand-in models and no API key:

```bash
uv run --group nemo-relay pytest tests/nemo_relay_plugin
```

## Related

- [Temporal plugin for NVIDIA NeMo Relay](https://github.com/temporalio/ai-integrations/tree/main/python/nemo_relay)
- [NVIDIA NeMo Relay](https://github.com/NVIDIA/NeMo-Relay)
- [NVIDIA NeMo Relay docs page](https://docs.temporal.io/develop/python/integrations/nemo-relay)
