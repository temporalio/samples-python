import asyncio
import io
import os
import re
import tarfile
import uuid

from claude_agent_sdk import (
    CLIConnectionError,
    Transport,
)
from temporalio import activity
from temporalio.claude_agent_sdk import (
    ConnectActivityInput,
    SubprocessConnector,
)

WORKSPACE = "/home/agent/workspace"
PROXY_MANAGED_KEY = "sk-ant-api03-proxy-managed"
FORWARDED_ENV = ("ANTHROPIC_BASE_URL", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")


async def sbx(*args: str, input: bytes | None = None) -> bytes:
    process = await asyncio.create_subprocess_exec(
        "sbx",
        *args,
        stdin=asyncio.subprocess.DEVNULL if input is None else asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    try:
        stdout, stderr = await process.communicate(input)
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()

    if process.returncode:
        message = stderr.decode(errors="replace").strip()
        raise RuntimeError(f"sbx {args[0]} failed: {message}")

    return stdout


def sandbox_name() -> str:
    """The sandbox of the Workflow that runs this Activity."""
    workflow_id = uuid.uuid5(uuid.NAMESPACE_URL, str(activity.info().workflow_id))
    return f"claude-sandbox-{workflow_id}"


def sandbox_env(request_env: dict[str, str]) -> dict[str, str]:
    # A loopback base URL becomes host.docker.internal, so the sandbox can reach
    # a gateway on the Worker's host.
    forwarded = {
        name: re.sub(r"//(127\.0\.0\.1|localhost)\b", "//host.docker.internal", value)
        for name in FORWARDED_ENV
        if (value := os.environ.get(name))
    }

    # Claude Code needs a key to start, so it gets a placeholder. The sandbox's
    # proxy swaps in the real key on requests to Anthropic.
    return {
        "ANTHROPIC_API_KEY": PROXY_MANAGED_KEY,
        **forwarded,
        **request_env,
    }


def tar(directory: str) -> bytes:
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        tar.add(directory, arcname=".")

    return archive.getvalue()


class SandboxConnector:
    async def connect(self, request: ConnectActivityInput) -> Transport:
        if request.user is not None:
            raise CLIConnectionError("Claude Code runs as the sandbox's agent user")

        name = sandbox_name()

        # "**" also reaches every port on the Worker's host through
        # host.docker.internal. Narrow it if that host runs services the agent
        # shouldn't reach.
        await sbx("policy", "allow", "network", "--sandbox", name, "**")

        # Register the key as the sandbox's "anthropic" service secret. The
        # sandbox's egress proxy injects it into outbound requests to Anthropic's
        # API hosts, so the key never enters the sandbox. Requests to any other
        # host, such as a custom ANTHROPIC_BASE_URL, go out without it.
        if key := os.environ.get("ANTHROPIC_API_KEY"):
            await sbx(
                "secret",
                "set",
                "anthropic",
                "--sandbox",
                name,
                "--force",
                input=key.encode(),
            )

        env_flags = [
            flag
            for key, value in sandbox_env(request.env).items()
            for flag in ("-e", f"{key}={value}")
        ]

        return await SubprocessConnector().connect(
            ConnectActivityInput(
                cli_path="sbx",
                args=[
                    "exec",
                    "-i",
                    *env_flags,
                    "-w",
                    request.cwd or WORKSPACE,
                    name,
                    request.cli_path or "claude",
                    *request.args,
                ],
                env={},
                max_buffer_size=request.max_buffer_size,
            )
        )
