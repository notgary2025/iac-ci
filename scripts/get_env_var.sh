#!/bin/bash

# Script to load deployment variables from DynamoDB and write to temporary .env file
# Usage: source scripts/get_env_var.sh [temp_id]
# If temp_id is not provided, one will be generated

set -e

log_info() {
    echo "[$(date '+%H:%M:%S')] $1"
}

# Get temp_id from parameter or generate one
if [ -z "$1" ]; then
    TEMP_ID=$(mktemp -u -t iac-ci-XXXXXX | xargs basename)
else
    TEMP_ID="$1"
fi

# Create directory if it doesn't exist
mkdir -p /tmp/${TEMP_ID}

# DynamoDB table and record ID
TABLE_NAME="iac-ci-setup"
RECORD_ID="deployment-config"
ENV_FILE="/tmp/${TEMP_ID}/.env"

# Get all variables from DynamoDB
log_info "Loading deployment variables from DynamoDB table $TABLE_NAME..."

RESULT=$(aws dynamodb get-item \
    --table-name "$TABLE_NAME" \
    --key "{\"_id\": {\"S\": \"$RECORD_ID\"}}" \
    --output json 2>/dev/null)

if [ -z "$RESULT" ] || echo "$RESULT" | grep -q '"Item": null'; then
    log_info "ERROR: No deployment configuration found in DynamoDB table $TABLE_NAME"
    log_info "Please run the installation script first."
    exit 1
fi

# Convert DynamoDB item to .env file format
echo "$RESULT" | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    if 'Item' in data:
        item = data['Item']
        # Skip the _id field
        for key, value_obj in item.items():
            if key != '_id' and 'S' in value_obj:
                # Escape special characters in value
                val = value_obj['S'].replace('\"', '\\\"').replace('\$', '\\\$').replace('\`', '\\\`')
                print(f'export {key}=\"{val}\"')
except Exception as e:
    sys.stderr.write(f'Error processing DynamoDB item: {e}\n')
    sys.exit(1)
" > "$ENV_FILE"

if [ $? -eq 0 ] && [ -f "$ENV_FILE" ]; then
    log_info "Environment variables loaded to $ENV_FILE"
    echo "$TEMP_ID"
else
    log_info "ERROR: Failed to load environment variables from DynamoDB"
    exit 1
fi

