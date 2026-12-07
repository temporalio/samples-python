from collections.abc import Mapping
from pathlib import Path

from temporalio import activity

from claude_agent_sdk_plugin.plugin_with_custom_transport.connector import (
    sandbox_name,
    sbx,
    tar,
)
from claude_agent_sdk_plugin.plugin_with_custom_transport.workflow import (
    PREPARE_SANDBOX,
    SAVE_TRANSCRIPT,
)

CLAUDE_HOME = "/home/agent/.claude"


# @@@SNIPSTART python-claude-agent-sdk-transport-hooks-activities
class SandboxHooks:
    def __init__(self, uploads: Mapping[str, str], transcripts: Path) -> None:
        self.uploads = dict(uploads)
        self.transcripts = transcripts

    @activity.defn(name=PREPARE_SANDBOX)
    async def prepare_sandbox(self) -> None:
        # One sandbox per Workflow, outliving the Worker and the Workflow, so a retried launch, or
        # a client that resumes the session after its Worker went away, finds the
        # session and the workspace in it.
        name = sandbox_name()
        created = name not in (await sbx("ls", "-q")).decode().split()
        if created:
            await sbx("create", "--name", name, "--no-progress", "claude")

        for path, directory in self.uploads.items():
            script = 'mkdir -p "$1" && tar -x -C "$1"'
            await sbx(
                "exec", "-i", name, "sh", "-c", script, "sh", path, input=tar(directory)
            )

        saved = self.transcripts / f"{name}.tar"
        if created and saved.exists():
            script = 'mkdir -p "$1" && tar -x -C "$1"'
            await sbx(
                "exec",
                "-i",
                name,
                "sh",
                "-c",
                script,
                "sh",
                CLAUDE_HOME,
                input=saved.read_bytes(),
            )

    @activity.defn(name=SAVE_TRANSCRIPT)
    async def save_transcript(self) -> None:
        name = sandbox_name()
        archive = await sbx("exec", name, "tar", "-c", "-C", CLAUDE_HOME, "projects")

        self.transcripts.mkdir(parents=True, exist_ok=True)
        (self.transcripts / f"{name}.tar").write_bytes(archive)


# @@@SNIPEND
