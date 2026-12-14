# Strands Agent on Bedrock AgentCore

This sample demonstrates how to run a [Strands Agents](https://strandsagents.com/) agent as a
Temporal Workflow, inside an [Amazon Bedrock AgentCore
Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime.html).

It combines three things:

- The [Temporal Strands
  plugin](https://docs.temporal.io/develop/python/integrations/strands-agents),
  installed as the standalone `temporalio-strands-agents` package (requires Temporal Python SDK 1.36.0 or later),
  which runs the agent inside a Workflow and turns every model call into a
  Temporal Activity -- so model invocations get durable retries, timeouts, and
  crash recovery.
- The [AgentCore Code
  Interpreter](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/code-interpreter-getting-started.html)
  as the agent's tool, so it validates its answers by running Python in a managed
  sandbox instead of doing arithmetic in its head. The Temporal plugin enables wrapping the tool with an activity.
- [Temporal Serverless Workers](https://docs.temporal.io/serverless-workers) to launch the AgentCore Runtime when
workflows kick off.

## Prerequisites

- A [Temporal Cloud](https://temporal.io/cloud) namespace (or a self-hosted
  Temporal cluster reachable from AgentCore)
- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Node.js 20+ -- the [AgentCore CLI](https://github.com/aws/agentcore-cli) **1.x or later** is an
  npm package: `npm install -g @aws/agentcore@latest`. `agentcore.json` uses the 1.x project
  format, which the v0 CLI cannot read.
- AWS CLI configured, and the [AWS
  CDK](https://docs.aws.amazon.com/cdk/v2/guide/getting_started.html) bootstrapped
  in the target account/region (`cdk bootstrap`)
- AWS permissions for the AgentCore CLI (S3, IAM, CloudFormation): see [Use the
  AgentCore
  CLI](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-permissions.html#runtime-permissions-cli)
- Access to an [Amazon
  Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/model-access-modify.html)
  foundation model in your region -- the agent uses the plugin's default
  `BedrockModel()`


Docker is not needed. With the CodeZip build there is no image: the CLI uploads a
zip of this directory and the platform runs it on a managed Python runtime, which
also takes care of AgentCore's ARM64 (Graviton) requirement.

## Files

| File | Description |
|------|-------------|
| `agentcore_worker.py` | Runtime entry point -- a `BedrockAgentCoreApp` that runs the Worker |
| `workflows.py` | `StrandsAgentWorkflow` -- a `TemporalAgent` with the code interpreter tool |
| `activities.py` | `execute_code` -- the AgentCore Code Interpreter, wrapped as a Temporal Activity |
| `starter.py` | Helper program to start a Workflow execution from a local machine |
| `agentcore/agentcore.json` | AgentCore project config -- the runtime definition (entry point, env vars, lifecycle) |
| `agentcore/aws-targets.json` | AWS account and region to deploy into |
| `bin/deployment-env.sh` | Exports the runtime/endpoint ARNs and Temporal settings the later setup steps use |
| `bin/mk-invoke-role.sh` | Creates the role Temporal Cloud assumes to invoke the runtime |
| `iam-role-for-temporal-agentcore-invoke.yaml` | CloudFormation template for that role |
| `runtime_secrets.py` | Loads `TEMPORAL_API_KEY` from Secrets Manager when the Worker starts |
| `secrets-policy.json` | Grants the runtime's execution role read access to the `temporal-strands-agent/keys` secret |
| `bin/put-secrets.sh` | Creates/updates that secret from your shell environment |
| `code-interpreter-policy.json` | Code Interpreter permissions, attached to the runtime's execution role via `additionalPolicies` |
| `bin/create-runtime.sh` | Creates/updates the runtime with the AgentCore CLI |


## Determining Busy vs Idle

AgentCore has two levers to control timeouts: idle and max. The idle timeout allows the runtime to exit early when there
is no more work for it to do. The max timeout determines the max amount of time a session is allowed to run. A naive
approach would be to have the Temporal worker spin up and never shutdown on its own. However, the max timeout doesn't
offer graceful shutdown and it would defeat the purpose of AgentCore's idle timer.

This sample, includes a ActivityTracker which intercepts the Worker activity and keeps the worker alive. If the worker sits
idle for AGENTCORE_DEBOUNCE_SECONDS, it will shutdown and enable AgentCore to exit based on idle timer. The idle timer
in this configuration can be very short since there is no temporal worker running when idle.

## Setup

This sample opts to utilize the new AgentCore CLI for creating and updating both the Runtime and Runtime Endpoint.

### 1. Choose the AWS account and region

Edit `agentcore/aws-targets.json` with the account ID and region to deploy into. AgentCore is only available in
[certain regions](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/agentcore-regions.html), and the region
needs the Bedrock model enabled.

### 2. Configure the Temporal connection

The Worker reads its connection details from the runtime's environment, so edit
the `envVars` on the runtime in `agentcore/agentcore.json`:

| Variable | Description |
|----------|-------------|
| `TEMPORAL_ADDRESS` | Namespace endpoint, e.g. `<ns>.<account>.tmprl.cloud:7233` |
| `TEMPORAL_NAMESPACE` | Namespace, e.g. `<ns>.<account>` |
| `TEMPORAL_SECRET_ID` | Secrets Manager secret holding the Temporal Cloud API key (default `temporal-strands-agent/keys`; TLS is enabled automatically) |
| `TEMPORAL_TASK_QUEUE` | Task Queue to poll (defaults to `workflows.TASK_QUEUE`) |
| `TEMPORAL_DEPLOYMENT_NAME` / `TEMPORAL_BUILD_ID` | **Required.** Worker Deployment name and Build ID. The Worker always registers a Worker Deployment Version, and refuses to start without these -- a defaulted build ID would silently strand Workflows on a version nothing is polling |
| `AWS_REGION` | Region for the agent's Bedrock model calls and its Code Interpreter sessions |
| `CODE_INTERPRETER_IDENTIFIER` | Optional; overrides the default `aws.codeinterpreter.v1` sandbox |
| `AGENTCORE_DEBOUNCE_SECONDS` | How long the Worker keeps polling after it goes idle (default `60`) |

The API key itself stays out of `agentcore.json`, and so out of git. The Worker
reads it when it starts, from the AWS Secrets Manager secret named by
`TEMPORAL_SECRET_ID`. Store it there:

```bash
export TEMPORAL_API_KEY=<your-api-key>
./bin/put-secrets.sh
```

The script creates (or updates) the secret in the region of the `default` target
in `agentcore/aws-targets.json`, the region the runtime deploys to. To use a
different target, pass it as the second argument:
`./bin/put-secrets.sh temporal-strands-agent/keys <target>`. If you change the
secret's name, update `TEMPORAL_SECRET_ID` and the resource in
`secrets-policy.json` to match.

`secrets-policy.json` grants the runtime's execution role read access to that
secret; `agentcore.json` attaches it under `additionalPolicies`.

### 3. Create the runtime and its endpoint

```bash
./bin/create-runtime.sh
```

This zips this directory, uploads it, and deploys the runtime through CDK (`agentcore deploy` validates the config as
part of the build). (`.git`, `.venv`, `__pycache__` and `node_modules` are excluded from the zip.)

For changes that can replay existing histories, set `runtimes[0].endpoints.temporal.version` in
`agentcore/agentcore.json` to the new runtime version before each redeploy, then re-run the script. Use `2` for the
first update after version `1`, and advance it for each later runtime version. The named `temporal` endpoint is pinned
to this value; updating the runtime alone moves only `DEFAULT`, so Temporal would still invoke the old code.
For incompatible changes, follow the rollout steps below instead of replacing the runtime used by pinned Workflows.

`agentcore deploy` also creates the runtime's execution role, so there is nothing to configure for it. What that role
does not grant by default is Code Interpreter access and read access to the API key secret, both of which this sample
needs, so `agentcore.json` points at policy files that are attached to it:

```json
"additionalPolicies": ["code-interpreter-policy.json", "secrets-policy.json"]
```

It also creates the **runtime endpoint** that Temporal Cloud invokes. The endpoint is declared alongside the runtime in
`agentcore/agentcore.json`. You can find the Endpoint ARN in the CloudFormation Stack Output displayed after running
`create-runtime.sh` or found in the AWS Console.


On the first run this step also generates `agentcore/cdk/`, the CDK app that `agentcore deploy` synthesizes. That
scaffold is generated boilerplate -- it reads `agentcore.json` and `aws-targets.json` at synth time and holds nothing
specific to this sample -- so it is gitignored rather than checked in.

The deployed runtime's name is `<project>_<target>_<runtime>`, i.e. `TemporalAgent_default_temporal_strands_worker`, and
AgentCore caps it at 48 characters. If you add a target to `aws-targets.json`, keep its name to 10 characters or fewer.

### 4. Create the Temporal Cloud invoke role

The remaining steps need the ARNs of the runtime and its `temporal` endpoint, plus the Temporal settings from
`agentcore.json`. `bin/deployment-env.sh` looks them all up -- the ARNs from the stack step 3 deployed -- and prints
them as `export` lines. Load them into your shell (`TEMPORAL_API_KEY` should still be exported from step 2; the
`temporal` CLI and `starter.py` read it along with the rest):

```bash
eval "$(./bin/deployment-env.sh)"
```

That sets `AWS_REGION`, `RUNTIME_ARN`, `ENDPOINT_ARN`, `TEMPORAL_ADDRESS`, `TEMPORAL_NAMESPACE`, `TEMPORAL_TASK_QUEUE`,
`TEMPORAL_DEPLOYMENT_NAME` and `TEMPORAL_BUILD_ID`. Pass a target name as an argument if you deployed to one other
than `default`.

With Serverless Workers, Temporal Cloud assumes a role in your account and calls the endpoint when Tasks arrive. The
role's trust policy only lets Temporal Cloud assume it when it presents your **External ID**, a value you choose that
guards against another Temporal Cloud user pointing their Worker Deployment at your role. Generate one, then create
the role:

```bash
export EXTERNAL_ID="$(uuidgen)"
export INVOKE_ROLE_ARN="$(./bin/mk-invoke-role.sh temporal-strands-invoke-role "$EXTERNAL_ID" "$RUNTIME_ARN")"
```

That deploys `iam-role-for-temporal-agentcore-invoke.yaml` as the CloudFormation stack `temporal-strands-invoke-role`,
waits for it, and prints the role's ARN. The role grants `bedrock-agentcore:InvokeAgentRuntime` and
`bedrock-agentcore:GetAgentRuntimeEndpoint` on the runtime and its endpoints, and trusts Temporal Cloud's principals
only under your External ID.

### 5. Set up the Worker Deployment Version

The Worker always registers the Worker Deployment Version named by
`TEMPORAL_DEPLOYMENT_NAME` / `TEMPORAL_BUILD_ID`, and pins Workflows to it. Create
the deployment and version, attaching the AgentCore endpoint and invoke role so
Temporal Cloud knows what to invoke, then set the version as current:

```bash
temporal worker deployment create \
      --name "$TEMPORAL_DEPLOYMENT_NAME"

temporal worker deployment create-version \
      --deployment-name "$TEMPORAL_DEPLOYMENT_NAME" \
      --build-id "$TEMPORAL_BUILD_ID" \
      --aws-agentcore-endpoint-arn "$ENDPOINT_ARN" \
      --aws-agentcore-assume-role-arn "$INVOKE_ROLE_ARN" \
      --aws-agentcore-assume-role-external-id "$EXTERNAL_ID"

temporal worker deployment set-current-version \
      --deployment-name "$TEMPORAL_DEPLOYMENT_NAME" \
      --build-id "$TEMPORAL_BUILD_ID" \
      --allow-no-pollers
```

Don't skip `set-current-version`. Until a version is current, new Workflows are
unversioned: their Tasks wait on the unversioned queue, which this versioned
Worker never polls, so nothing runs. (Setting the version as current afterwards
routes that backlog to it.) `--allow-no-pollers` is needed because a
scale-to-zero Worker usually isn't polling when you run this, and the CLI
otherwise refuses.

For a change that cannot replay existing histories, deploy a separate runtime for the new Build ID:

1. Keep the old project directory, deployed runtime, and `temporal` endpoint available for Workflows pinned to
   the old Build ID. For example, an upgrade from `1.0.0` to `1.1.0` must retain the `1.0.0` runtime and endpoint.
2. Check out the new code in a separate directory. In its `agentcore/agentcore.json`, choose a new project `name`,
   update the `agentcore:project-name` tag to match, and choose a short runtime `name`, such as `worker_v2`.
   Keep `<project>_<target>_<runtime>` within AgentCore's 48-character limit. Choose a new `TEMPORAL_BUILD_ID`, and set
   `workflows.BUILD_ID` to match. If the old Build ID is `1.0.0`, for example, use `1.1.0`; a fresh deployment of
   this sample already uses `1.1.0`. Keep the same Namespace, Task Queue, and `TEMPORAL_DEPLOYMENT_NAME`.
3. Set the new runtime's `endpoints.temporal.version` to `1`, then run `./bin/create-runtime.sh` from the new directory.
   Use a fresh CDK scaffold rather than copying the old `agentcore/cdk/`. This creates a separate runtime and endpoint,
   leaving the old deployment intact. On later compatible redeploys of that runtime, advance the endpoint version
   as described in Step 3 above.
4. Repeat the invoke-role step for the new runtime ARN. Run `temporal worker deployment create-version` with the
   new endpoint ARN, its invoke role, the new Build ID, and the existing Deployment name. Do not change the endpoint
   registered for the old Build ID.
5. Set the new Worker Deployment Version as current. Keep the old runtime and endpoint until no Workflows remain
   pinned to the old version, then remove them.

Changing only `TEMPORAL_BUILD_ID` and redeploying the existing runtime does not preserve the old code for pinned runs.

See [Worker
deployments](https://docs.temporal.io/production-deployment/worker-deployments).

### 6. Run the agent

`starter.py` reads the same connection variables the Worker uses, which step 4
exported into your shell, so run it from this directory:

```bash
uv run python starter.py
uv run python starter.py "Calculate the first 10 Fibonacci numbers."
```

Nothing else is needed: Temporal Cloud sees the Tasks on the Task Queue, invokes
the runtime endpoint, the Worker starts inside AgentCore, drains the queue, and
shuts itself down once idle.

The invocation itself returns straight away with `{"message": "worker starting"}`
rather than being held open for the whole polling window. The Worker runs as an
[async
task](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-long-run.html):
`add_async_task` keeps `/ping` on `HealthyBusy`, which is what keeps the AgentCore
session alive past its idle timeout, and `complete_async_task` releases it once
the Worker has drained. An invocation that arrives while a Worker is already
polling is acknowledged with `"worker already polling"` instead of starting a
second one.

Each Workflow execution gets its own sandbox, named after its Workflow ID.

The default prompt asks the agent to verify a claim by running code, so you
should see it open a sandbox and execute Python. In the Workflow history that
shows up as alternating `invoke_model` and `execute_code` Activities:

```bash
temporal workflow show --workflow-id agentcore-strands-workflow-id-1
```

Follow the Worker from the AgentCore side with `agentcore logs runtime --name temporal_strands_worker --tail`.
