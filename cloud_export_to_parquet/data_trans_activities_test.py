import json
from io import BytesIO

import pyarrow.parquet as parquet
from temporalio.api.export.v1 import ExportedExecutions

from cloud_export_to_parquet.data_trans_activities import (
    convert_proto_to_parquet_flatten,
)


def test_activity_closed_callback_round_trips_through_parquet():
    executions = ExportedExecutions()
    response = executions.activities.add().activity
    response.info.activity_id = "with-callback"
    response.callbacks.add().trigger.activity_closed.SetInParent()
    executions.activities.add().activity.info.activity_id = "without-callback"

    frame = convert_proto_to_parquet_flatten(executions)
    result = parquet.read_table(BytesIO(frame.to_parquet(index=False)))

    assert result["ActivityId"].to_pylist() == ["with-callback", "without-callback"]
    callback, absent_callback = result["activity_callbacks"].to_pylist()
    assert json.loads(callback) == [{"trigger": {"activityClosed": {}}}]
    assert absent_callback is None
