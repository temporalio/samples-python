# Hello World

Two Activities that record their work with NeMo Relay, and one Relay trace for the Workflow run. `read_temperature` makes a Relay-managed tool call. `write_summary` records a Relay event. The Workflow has no Relay code: `NeMoRelayPlugin` on the Client sends Relay's context with each Activity, so both Activities report to the trace of the run.

## What this sample demonstrates

- `NeMoRelayPlugin` on `Client.connect(...)`, which the Worker inherits
- Relay calls inside an Activity: `nemo_relay.tools.execute` and `nemo_relay.scope.event`
- The scope `RunActivity:<activity type>` that the plugin opens around each Activity attempt
- The trace ID of a run, which is its first Run ID without the dashes

## Running the sample

Prerequisites: `uv sync --group nemo-relay` and a running Temporal dev server (`temporal server start-dev`).

```bash
# Terminal 1
uv run nemo_relay_plugin/hello_world/run_worker.py

# Terminal 2
uv run nemo_relay_plugin/hello_world/run_workflow.py
```

The starter prints the result, the Run ID and the ID of the Relay trace that each Activity reported to. The two trace IDs are equal, and they are the Run ID without its dashes:

```
Result: dgx-03 is at 93 C
Workflow Run ID: 01a23d35-d418-746c-bf7c-1cab70955c3e
Relay trace ID:  01a23d35d418746cbf7c1cab70955c3e
Relay trace ID:  01a23d35d418746cbf7c1cab70955c3e
```

The Worker prints the Relay events of both Activities. Every line ends with the same trace root, the Run ID:

```
[relay] function start  RunActivity:read_temperature               trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
[relay] tool start      read_sensor                                trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
[relay] tool end        read_sensor                                trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
[relay] function end    RunActivity:read_temperature               trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
[relay] function start  RunActivity:write_summary                  trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
[relay] mark            summary_written                            trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
[relay] function end    RunActivity:write_summary                  trace root 01a23d35-d418-746c-bf7c-1cab70955c3e
```

## Files

| File | Description |
|------|-------------|
| `activities.py` | `read_temperature` and `write_summary`, which record their work with Relay |
| `workflow.py` | `HelloWorldWorkflow`, which runs the two Activities |
| `run_worker.py` | Puts `NeMoRelayPlugin` on the Client, starts the Worker |
| `run_workflow.py` | Starts the Workflow, prints the result, the Run ID and the trace IDs |
