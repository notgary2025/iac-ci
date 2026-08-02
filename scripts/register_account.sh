#!/usr/bin/env bash
# Register one target account alias used by folder configuration.
set -euo pipefail
# ref 4353245 - iac-ci remote executor consistency naming
REGION=us-east-1; TABLE=iac-ci-settings; ROLE_NAME="${IAC_CI_ROLE_NAME:-iac-ci-executor-remote}"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h) echo 'Usage: register_account.sh --alias ALIAS --account-id 12_DIGITS [--role-name NAME] [--external-id ID] [--max-ttl SECONDS] [--region REGION] [--table TABLE]'; exit 0 ;;
    --alias) ALIAS="$2"; shift 2 ;; --account-id) ACCOUNT_ID="$2"; shift 2 ;;
    --role-name) ROLE_NAME="$2"; shift 2 ;; --external-id) EXTERNAL_ID="$2"; shift 2 ;;
    --max-ttl) MAX_TTL="$2"; shift 2 ;; --region) REGION="$2"; shift 2 ;; --table) TABLE="$2"; shift 2 ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done
for var in ALIAS ACCOUNT_ID; do [[ -n "${!var:-}" ]] || { echo "Error: --${var,,} is required" | sed 's/_/-/g'; exit 1; }; done
[[ "$ACCOUNT_ID" =~ ^[0-9]{12}$ ]] || { echo 'Error: account-id must be 12 digits' >&2; exit 1; }
[[ "$ROLE_NAME" =~ ^[A-Za-z0-9+=,.@_-]{1,64}$ ]] || { echo 'Error: invalid role-name' >&2; exit 1; }
[[ -z "${MAX_TTL:-}" || ( "$MAX_TTL" =~ ^[0-9]+$ && "$MAX_TTL" -ge 900 ) ]] || { echo 'Error: max-ttl must be an integer >= 900' >&2; exit 1; }
fields="\"pk\":{\"S\":\"account\"},\"sk\":{\"S\":\"$ALIAS\"},\"account_id\":{\"S\":\"$ACCOUNT_ID\"},\"role_name\":{\"S\":\"$ROLE_NAME\"}"
[[ -z "${EXTERNAL_ID:-}" ]] || fields+=",\"external_id\":{\"S\":\"$EXTERNAL_ID\"}"
[[ -z "${MAX_TTL:-}" ]] || fields+=",\"max_ttl\":{\"N\":\"$MAX_TTL\"}"
item="{$fields}"
aws dynamodb put-item --region "$REGION" --table-name "$TABLE" --item "$item"
echo "Registered account alias $ALIAS ($ACCOUNT_ID) with role $ROLE_NAME"
echo "Reminder: add $ACCOUNT_ID to target_account_ids and re-run just deploy before using this account."
