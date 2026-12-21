# Failure modes

An agent whose two tool calls go wrong in two different ways, so you can see what Temporal and NeMo Relay record for each. `restart_node` fails on its first attempt, and Temporal retries it. A Relay guardrail never allows `wipe_node`, so that Activity fails with an error that Temporal does not retry, and the model gets the rejection as the tool's output. The model is scripted, so both failures happen on every run and the sample needs no API key.

## What this sample demonstrates

- A retry in the same Relay trace as the first attempt. Each attempt has its own `RunActivity:` scope, tagged `temporal.attempt`.
- A guardrail rejection. The Activity fails with an `ApplicationError` of type `RelayGuardrailRejected`, and its own code never runs.
- The Activity type of a governed tool, `nemo_relay.governed.<activity name>`
- A Workflow that completes after both failures, because the model gets the rejection as the tool's output

## Running the sample

Prerequisites: `uv sync --group nemo-relay` and a running Temporal dev server (`temporal server start-dev`).

```bash
# Terminal 1
uv run nemo_relay_plugin/failure_modes/run_worker.py

# Terminal 2
uv run nemo_relay_plugin/failure_modes/run_workflow.py
```

The starter prints the agent's answer, then how each governed tool call went, read from the Workflow's Event History:

```
Result: Restarted dgx-03. Policy did not allow the wipe.
nemo_relay.governed.restart_node: completed on attempt 2
nemo_relay.governed.wipe_node: failed with RelayGuardrailRejected on attempt 1, not retried
```

The Worker prints the Relay events and logs both failures. The scope `RunActivity:nemo_relay.governed.restart_node` appears twice, once per attempt, with the first attempt's `RuntimeError` between them. For `wipe_node` the guardrail `never-wipe-a-node` runs and no `tool start` line follows, because Relay stops at the rejection:

```
[relay] function start  RunActivity:nemo_relay.governed.wipe_node  trace root 01a23d37-1414-71f4-8e9b-bed8bdb033d6
[relay] guardrail start never-wipe-a-node                          trace root 01a23d37-1414-71f4-8e9b-bed8bdb033d6
[relay] guardrail end   never-wipe-a-node                          trace root 01a23d37-1414-71f4-8e9b-bed8bdb033d6
[relay] mark            wipe_node                                  trace root 01a23d37-1414-71f4-8e9b-bed8bdb033d6
[relay] function end    RunActivity:nemo_relay.governed.wipe_node  trace root 01a23d37-1414-71f4-8e9b-bed8bdb033d6
```

## Files

| File | Description |
|------|-------------|
| `activities.py` | `restart_node`, which fails on its first attempt, and `wipe_node` |
| `policy.py` | The Relay guardrail that rejects every call of `wipe_node` |
| `model.py` | The scripted model that asks for both tools |
| `workflow.py` | `FailureModesWorkflow`, with both Activities as governed tools |
| `run_worker.py` | Puts `NeMoRelayPlugin` and `OpenAIAgentsPlugin` on the Client, registers the guardrail, starts the Worker |
| `run_workflow.py` | Starts the Workflow, prints the result and how each governed tool call went |
