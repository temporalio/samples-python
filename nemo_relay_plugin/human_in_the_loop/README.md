# Human in the loop

An OpenAI Agents SDK agent that triages a GPU fleet on [NVIDIA NIM](https://build.nvidia.com/). The agent can open maintenance tickets, and a NeMo Relay guardrail says that a person must approve a P0 ticket. When the model asks for one, the guardrail rejects the call, and the Workflow records a pending approval and waits. No process has to stay alive during the wait. A person decides through an Update. After an approval the ticket Activity runs. After a denial the model gets the denial as the tool's output.

## What this sample demonstrates

- `relay_openai_client`, which runs each model call through Relay
- `governed_activity_as_tool`, which runs a tool through Relay's guardrails
- `requires_temporal_approval`, a Relay guardrail that asks the Workflow whether a person approved the call
- The `tool_approvals` Query and the `approve_tool` Update that the plugin adds to the Workflow
- A decision that covers one tool call, the one its `tool_call_id` names

## Running the sample

Prerequisites: `uv sync --group nemo-relay`, a running Temporal dev server (`temporal server start-dev`) and an NVIDIA API key in the Worker's terminal:

```bash
export NVIDIA_API_KEY=...
```

```bash
# Terminal 1
uv run nemo_relay_plugin/human_in_the_loop/run_worker.py

# Terminal 2
uv run nemo_relay_plugin/human_in_the_loop/run_workflow.py
```

The starter polls the `tool_approvals` Query. When the model asks for a P0 ticket, the starter prints the tool call that waits and asks for a decision:

```
open_maintenance_ticket needs an approval: A P0 ticket takes the node out of service, so a person must approve it
  arguments: {'node_id': 'dgx-03', 'reason': 'thermal throttling at 96 C', 'priority': 'P0'}
  Approve? [y/N]
```

Answer `y`, and the ticket Activity runs and the agent's summary names the ticket. Answer `n`, and the model gets `Tool call denied by fleet-lead: ...` as the tool's output and no ticket is opened.

In the Workflow `nemo-relay-human-in-the-loop`, the Activity `nemo_relay.governed.open_maintenance_ticket` first fails with an `ApplicationError` of type `RelayApprovalRequired`. Its own code has not run at that point. After an approval the same Activity type runs again and completes.

The model decides which tools to call. The instructions tell it to use P0 for a node that is thermal throttling. If it picks another priority, the guardrail does not apply and the ticket opens at once.

Set `NIM_MODEL` in the starter's terminal to use another model than `nvidia/nemotron-3-super-120b-a12b`. Set `NIM_BASE_URL` in the Worker's terminal to use another OpenAI-compatible endpoint.

## Files

| File | Description |
|------|-------------|
| `activities.py` | `get_gpu_fleet_status` and `open_maintenance_ticket` |
| `policy.py` | The Relay guardrail: a P0 ticket needs a person's approval |
| `workflow.py` | `FleetTriageWorkflow`, with one plain tool and one governed tool |
| `run_worker.py` | Puts `NeMoRelayPlugin` and `OpenAIAgentsPlugin` on the Client, registers the guardrail, starts the Worker |
| `run_workflow.py` | Starts the Workflow, polls the Query, asks for each decision and sends the Update |
