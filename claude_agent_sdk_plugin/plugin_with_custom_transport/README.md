# Plugin with Custom Transport

Give Claude Code your own skill and MCP server by passing it a Claude Code plugin, and run Claude Code inside a [Docker Sandbox](https://docs.docker.com/ai/sandboxes/) instead of on the Worker.

A Claude Code plugin is a directory that bundles skills, MCP servers, agents, slash commands, and hooks. This sample's `haiku-writer` plugin has two parts:

- The `haiku` skill, which tells Claude to answer with a haiku signed `~ haiku-writer`, and to check it with `count_syllables` first.
- The `syllables` MCP server, which provides `count_syllables`. It uses only the standard library, so it runs on the sandbox's `python3` without installing anything.

```text
haiku-writer/
├── .claude-plugin/plugin.json
├── .mcp.json
├── servers/syllables.py
└── skills/haiku/SKILL.md
```

## What this shows

- **Your plugins work as they do in Claude Code.** Pass the plugin through `ClaudeAgentOptions.plugins`, and Claude picks up its skills and starts its MCP servers. The Workflow only has to allow the MCP tool, which Claude Code names `mcp__plugin_haiku-writer_syllables__count_syllables`.
- **Bring your own runtime.** A connector decides where Claude Code runs. `SandboxConnector` puts it in a Docker Sandbox, and the Workflow code doesn't change: it still uses a plain `TemporalClaudeSDKClient(options)`.
- **The sandbox outlives the Worker.** A `before_connect` transport hook creates a sandbox for each Workflow and copies the plugin in before Claude Code starts. The Workflow names the plugin's path in the sandbox. You manage the sandbox's lifecycle: it stays until you remove it.
- **Transport hooks keep the session recoverable.** An `after_turn` hook saves Claude Code's session transcript and workspace from the sandbox after each turn, and the `before_connect` hook restores them into a sandbox it had to create, such as one on a new machine. Both hooks run Activities on the same host as Claude Code, which the Worker registers with `hook_activities`.
- **The API key stays out of history and out of the sandbox.** The Worker hands the key to the sandbox's proxy, and Claude Code only ever sees a placeholder.

## Prerequisites

[Docker Sandboxes](https://docs.docker.com/ai/sandboxes/) (`sbx`) installed on the Worker's machine and signed in (`sbx login`).

## Run it

All commands run from the repository root. Start a Temporal dev server in a separate terminal:

```bash
temporal server start-dev
```

Start the Worker in another terminal:

```bash
uv run --group claude-agent-sdk claude_agent_sdk_plugin/plugin_with_custom_transport/run_worker.py
```

The Worker runs offline: everything runs for real, including the sandbox and the plugin's MCP server, except the model, which follows a script. To use the real model, put `ANTHROPIC_API_KEY=...` in front of the command.

Ask for a haiku from a third terminal:

```bash
temporal workflow execute \
  --type PluginWithCustomTransportWorkflow \
  --task-queue claude-agent-sdk-plugin-with-custom-transport \
  --workflow-id plugin-with-custom-transport \
  --input '"Write a haiku about durable execution."'
```

## Expected behavior

The result is a haiku followed by the `~ haiku-writer` signature. Offline it is always:

```text
Workers fall and rise
history remembers all
the work carries on

~ haiku-writer
```

Offline, the model's replies are scripted, but the skill and the MCP server run for real in the sandbox. Open the run in the Temporal UI to see them:

- The `claude-agent-sdk-connect` Activity's input includes `--plugin-dir` and the plugin's path in the sandbox.
- The `claude-agent-sdk-read` Activities carry the skill's text and the MCP server's counts, `5`, `7`, and `5`.

Live, the wording is Claude's, and the signature shows Claude followed the skill.

The saved transcript and workspace go to `claude-sandbox-storage` in your temporary directory, standing in for object storage.

## Clean up

The sandbox stays after the Workflow completes, so you can look at its workspace. `sbx ls` lists it as `claude-sandbox-...`. Remove it with:

```bash
sbx rm --force claude-sandbox-...
```

## Files

| File | Description |
|------|-------------|
| `haiku-writer/` | The plugin: the `haiku` skill and the `syllables` MCP server |
| `connector.py` | `SandboxConnector`, which sets up the sandbox's network and API key and runs Claude Code there through `sbx` |
| `hooks.py` | `SandboxHooks`, the Activities the transport hooks run: create the sandbox, copy in the plugin, and save or restore the session transcript and workspace |
| `workflow.py` | `PluginWithCustomTransportWorkflow`: `TemporalClaudeSDKClient` with the plugin and the `before_connect` and `after_turn` hooks, which redoes the turn after a Worker restart |
| `run_worker.py` | Registers `ClaudeAgentSDKPlugin(connector=SandboxConnector(), hook_activities=[...])` and the offline answers |
