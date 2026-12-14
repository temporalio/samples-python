#!/bin/bash
set -euo pipefail

# ABOUTME: Prints `export` lines for the values the setup steps after the runtime deploy need.
# Use as: eval "$(./bin/deployment-env.sh [target])"
#
# Reads the Temporal settings from the runtime's envVars in agentcore/agentcore.json and the
# region from agentcore/aws-targets.json, and looks up the runtime and `temporal` endpoint ARNs in
# the CloudFormation stack `agentcore deploy` created (AgentCore-<project>-<target>). The Temporal
# variables also configure the `temporal` CLI and starter.py. TEMPORAL_API_KEY is not printed:
# export it yourself, as for bin/put-secrets.sh.

TARGET="${1:-default}"
SAMPLE_DIR="$(cd "$(dirname "$0")/.." && pwd)"

NAMES="$(python3 - "$SAMPLE_DIR/agentcore" "$TARGET" <<'EOF'
import json, sys

config_dir, target_name = sys.argv[1], sys.argv[2]
project = json.load(open(f"{config_dir}/agentcore.json"))
target = next(t for t in json.load(open(f"{config_dir}/aws-targets.json")) if t["name"] == target_name)
runtime = project["runtimes"][0]["name"]

# Names as the AgentCore CDK constructs derive them: underscores become dashes.
def dashed(*parts):
    return "-".join(p.replace("_", "-") for p in parts)

stack = dashed("AgentCore", project["name"], target_name)
print(
    target["region"],
    stack,
    dashed(stack, runtime, "RuntimeArn"),
    dashed(stack, "Endpoint", runtime, "temporal", "Arn"),
)
EOF
)"
read -r REGION STACK_NAME RUNTIME_EXPORT ENDPOINT_EXPORT <<< "$NAMES"

stack_output() {
  local value
  value="$(aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?ExportName=='$1'].OutputValue" --output text)"
  if [ -z "$value" ] || [ "$value" = "None" ]; then
    echo "No output exported as $1 in stack $STACK_NAME; has ./bin/create-runtime.sh run?" >&2
    exit 1
  fi
  echo "$value"
}

RUNTIME_ARN="$(stack_output "$RUNTIME_EXPORT")"
ENDPOINT_ARN="$(stack_output "$ENDPOINT_EXPORT")"

echo "export AWS_REGION=$REGION"
echo "export RUNTIME_ARN=$RUNTIME_ARN"
echo "export ENDPOINT_ARN=$ENDPOINT_ARN"
python3 - "$SAMPLE_DIR/agentcore/agentcore.json" <<'EOF'
import json, shlex, sys

env = {e["name"]: e["value"] for e in json.load(open(sys.argv[1]))["runtimes"][0]["envVars"]}
for name in ("TEMPORAL_ADDRESS", "TEMPORAL_NAMESPACE", "TEMPORAL_TASK_QUEUE",
             "TEMPORAL_DEPLOYMENT_NAME", "TEMPORAL_BUILD_ID"):
    print(f"export {name}={shlex.quote(env[name])}")
EOF
