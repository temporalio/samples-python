#!/bin/bash
set -euo pipefail

# Creates the IAM role that Temporal Cloud assumes to invoke your AgentCore
# runtime for Serverless Workers. The External ID is a value you choose (e.g.
# `uuidgen`); pass the same value to `temporal worker deployment create-version
# --aws-agentcore-assume-role-external-id`.
#
# This is not the runtime's execution role: `agentcore deploy` creates that one.
#
# Pass the runtime ARN (not the endpoint ARN): `eval "$(./bin/deployment-env.sh)"` sets it as
# RUNTIME_ARN. A trailing `*` is added so the role covers the runtime *and* its endpoints.
#
# Waits for the stack, then prints the role's ARN on stdout, so it can be captured:
#   INVOKE_ROLE_ARN="$(./bin/mk-invoke-role.sh <stack-name> "$EXTERNAL_ID" "$RUNTIME_ARN")"

STACK_NAME="${1:?Usage: mk-invoke-role.sh <stack-name> <external-id> <agent-runtime-arn>}"
EXTERNAL_ID="${2:?Usage: mk-invoke-role.sh <stack-name> <external-id> <agent-runtime-arn>}"
RUNTIME_ARN="${3:?Usage: mk-invoke-role.sh <stack-name> <external-id> <agent-runtime-arn>}"
SAMPLE_DIR="$(cd "$(dirname "$0")/.." && pwd)"

case "$RUNTIME_ARN" in
  *\*) ;;
  *) RUNTIME_ARN="$RUNTIME_ARN*" ;;
esac

aws cloudformation create-stack \
  --stack-name "$STACK_NAME" \
  --template-body "file://$SAMPLE_DIR/iam-role-for-temporal-agentcore-invoke.yaml" \
  --parameters \
    ParameterKey=AssumeRoleExternalId,ParameterValue="$EXTERNAL_ID" \
    ParameterKey=AgentRuntimeARNs,ParameterValue="$RUNTIME_ARN" \
  --capabilities CAPABILITY_NAMED_IAM \
  >/dev/null

echo "Waiting for stack $STACK_NAME..." >&2
aws cloudformation wait stack-create-complete --stack-name "$STACK_NAME"
aws cloudformation describe-stacks --stack-name "$STACK_NAME" \
  --query "Stacks[0].Outputs[?OutputKey=='RoleARN'].OutputValue" --output text
