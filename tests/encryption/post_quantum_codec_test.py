import dataclasses
import uuid

import pytest
import temporalio.converter
from cryptography.exceptions import InvalidTag
from temporalio.api.common.v1 import Payload
from temporalio.client import Client
from temporalio.worker import Worker

from encryption.post_quantum_codec import PostQuantumEncryptionCodec
from encryption.worker import GreetingWorkflow


async def test_workflow_with_post_quantum_codec(client: Client):
    new_config = client.config()
    new_config["data_converter"] = dataclasses.replace(
        temporalio.converter.default(), payload_codec=PostQuantumEncryptionCodec()
    )
    client = Client(**new_config)
    task_queue = f"tq-{uuid.uuid4()}"
    async with Worker(client, task_queue=task_queue, workflows=[GreetingWorkflow]):
        handle = await client.start_workflow(
            GreetingWorkflow.run,
            "Temporal",
            id=f"wf-{uuid.uuid4()}",
            task_queue=task_queue,
        )
        assert await handle.result() == "Hello, Temporal"

    # The server only has ciphertext
    async for event in handle.fetch_history_events():
        if event.HasField("workflow_execution_started_event_attributes"):
            [stored] = event.workflow_execution_started_event_attributes.input.payloads
            assert stored.metadata["encoding"] == b"binary/encrypted"
            assert b"Temporal" not in stored.data


async def test_post_quantum_codec_decodes_in_another_process():
    # A codec server holds the same ML-KEM key but has never seen the AES key
    original = Payload(metadata={"encoding": b"json/plain"}, data=b'"Temporal"')
    [encoded] = await PostQuantumEncryptionCodec().encode([original])
    [decoded] = await PostQuantumEncryptionCodec().decode([encoded])
    assert decoded == original


async def test_post_quantum_codec_rejects_a_different_key():
    [encoded] = await PostQuantumEncryptionCodec().encode(
        [Payload(metadata={"encoding": b"json/plain"}, data=b'"Temporal"')]
    )
    other_codec = PostQuantumEncryptionCodec(seed=bytes(64))
    with pytest.raises(InvalidTag):
        await other_codec.decode([encoded])
