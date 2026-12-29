import dataclasses
import uuid
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.client import Client
from temporalio.worker import (
    Interceptor,
    StartActivityInput,
    Worker,
    WorkflowInboundInterceptor,
    WorkflowInterceptorClassInput,
    WorkflowOutboundInterceptor,
)

from polling.infrequent.activities import compose_greeting
from polling.infrequent.workflows import GreetingWorkflow


class _OneSecondRetries(Interceptor):
    """Retries Activities after 1 second instead of the sample's 60.

    The time-skipping test server does not skip an Activity's retry backoff, so
    the sample's four 60-second retries would take four real minutes.
    """

    def workflow_interceptor_class(
        self, input: WorkflowInterceptorClassInput
    ) -> type[WorkflowInboundInterceptor]:
        return _Inbound


class _Inbound(WorkflowInboundInterceptor):
    def init(self, outbound: WorkflowOutboundInterceptor) -> None:
        super().init(_Outbound(outbound))


class _Outbound(WorkflowOutboundInterceptor):
    def start_activity(self, input: StartActivityInput) -> workflow.ActivityHandle[Any]:
        assert input.retry_policy is not None
        input.retry_policy = dataclasses.replace(
            input.retry_policy, initial_interval=timedelta(seconds=1)
        )
        return super().start_activity(input)


async def test_infrequent_polling_workflow(client: Client):
    # Start a worker that hosts the workflow and activity implementations.
    task_queue = f"tq-{uuid.uuid4()}"
    async with Worker(
        client,
        task_queue=task_queue,
        workflows=[GreetingWorkflow],
        activities=[compose_greeting],
        interceptors=[_OneSecondRetries()],
    ):
        # The sample's starter reuses one Workflow ID, so run it twice.
        workflow_id = f"infrequent-polling-{uuid.uuid4()}"
        for _ in range(2):
            result = await client.execute_workflow(
                GreetingWorkflow.run,
                "Temporal",
                id=workflow_id,
                task_queue=task_queue,
                execution_timeout=timedelta(seconds=30),
            )
            assert result == "Hello, Temporal!"
