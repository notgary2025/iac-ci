#!/usr/bin/env bash
#
# Register a repository in the iac-ci-settings DynamoDB table.
#
# Usage:
#   ./register_repo.sh \
#     --trigger-id <trigger_id> \
#     --repo-name <org/repo> \
#     --git-url <https://github.com/org/repo.git> \
#     --secret <webhook_hmac_secret> \
#     --github-token-ssm <ssm_path> \
#     --engine-api-url <engine_api_url> \
#     --engine-secret <engine_webhook_secret> \
#     [--region <aws_region>] \
#     [--table <table_name>]

set -euo pipefail

REGION="us-east-1"
TABLE="iac-ci-settings"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --trigger-id)         TRIGGER_ID="$2"; shift 2 ;;
    --repo-name)          REPO_NAME="$2"; shift 2 ;;
    --git-url)            GIT_URL="$2"; shift 2 ;;
    --secret)             SECRET="$2"; shift 2 ;;
    --github-token-ssm)   GITHUB_TOKEN_SSM="$2"; shift 2 ;;
    --engine-api-url)     ENGINE_API_URL="$2"; shift 2 ;;
    --engine-secret)      ENGINE_SECRET="$2"; shift 2 ;;
    --region)             REGION="$2"; shift 2 ;;
    --table)              TABLE="$2"; shift 2 ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

for var in TRIGGER_ID REPO_NAME GIT_URL SECRET GITHUB_TOKEN_SSM ENGINE_API_URL ENGINE_SECRET; do
  if [[ -z "${!var:-}" ]]; then
    echo "Error: --${var,,} is required" | sed 's/_/-/g'
    exit 1
  fi
done

aws dynamodb put-item \
  --region "$REGION" \
  --table-name "$TABLE" \
  --item "$(cat <<EOF
{
  "trigger_id": {"S": "$TRIGGER_ID"},
  "repo_name": {"S": "$REPO_NAME"},
  "git_url": {"S": "$GIT_URL"},
  "secret": {"S": "$SECRET"},
  "ssm_iac_ci_github_token": {"S": "$GITHUB_TOKEN_SSM"},
  "engine_api_url": {"S": "$ENGINE_API_URL"},
  "engine_webhook_secret": {"S": "$ENGINE_SECRET"},
  "aws_default_region": {"S": "$REGION"}
}
EOF
)"

echo "Registered $REPO_NAME with trigger_id=$TRIGGER_ID"
echo "Webhook URL: <api-gateway-url>/webhook/$TRIGGER_ID"
