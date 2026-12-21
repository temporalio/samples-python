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
    SAVE_SANDBOX,
)

AGENT_HOME = "/home/agent"


# @@@SNIPSTART python-claude-agent-sdk-transport-hooks-activities
class SandboxHooks:
    def __init__(self, uploads: Mapping[str, str], storage: Path) -> None:
        self.uploads = dict(uploads)
        self.storage = storage

    @activity.defn(name=PREPARE_SANDBOX)
    async def prepare_sandbox(self) -> None:
        # One sandbox per Workflow, outliving the Worker and the Workflow, so a retried launch, or
        # a client that resumes the session after its Worker went away, finds the
        # session and the workspace in it.
        name = sandbox_name()
        archives = {path: tar(directory) for path, directory in self.uploads.items()}

        if name not in (await sbx("ls", "-q")).decode().split():
            await sbx("create", "--name", name, "--no-progress", "claude")

            saved = self.storage / f"{name}.tar"
            if saved.exists():
                archives[AGENT_HOME] = saved.read_bytes()

        for path, archive in archives.items():
            script = 'mkdir -p "$1" && tar -x -C "$1"'
            await sbx("exec", "-i", name, "sh", "-c", script, "sh", path, input=archive)

    @activity.defn(name=SAVE_SANDBOX)
    async def save_sandbox(self) -> None:
        name = sandbox_name()
        archive = await sbx(
            "exec", name, "tar", "-c", "-C", AGENT_HOME, ".claude/projects", "workspace"
        )

        self.storage.mkdir(parents=True, exist_ok=True)
        (self.storage / f"{name}.tar").write_bytes(archive)


# @@@SNIPEND
