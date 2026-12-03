# Cloud Export to parquet sample

This is an example workflow to convert exported file from proto to parquet file. The workflow is an hourly schedule. 

The sample reads both `ExportedExecutions` and legacy `WorkflowExecutions` files. Each
input file produces one Parquet file with one row per workflow history event and one
row per standalone activity execution. Standalone activity rows include `ActivityId`,
`RunId`, and flattened activity details in `activity_` columns. When present,
`activity_callbacks` contains a JSON string for the callback list.

Please make sure your python version is 3.10 or above. For this sample, run:

    uv sync --group=cloud-export-to-parquet

Before you start, please modify workflow input in `create_schedule.py` with your s3 bucket and namespace. Also make sure you've the right AWS permission set up in your environment to allow this workflow read and write to your s3 bucket. 

To run, first see [README.md](../README.md) for prerequisites. Then, run the following from the root directory to start the worker:

```bash
uv run cloud_export_to_parquet/run_worker.py
```

This will start the worker. Then, in another terminal, run the following to execute the schedule:

```bash
uv run cloud_export_to_parquet/create_schedule.py
```

The workflow should convert exported file in your input s3 bucket to parquet in your specified location.
