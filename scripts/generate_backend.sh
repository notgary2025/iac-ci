#!/usr/bin/env bash
set -euo pipefail

# Generates a backend.tf file in the specified directory for S3 remote state.
#
# Usage: generate_backend.sh <bucket_name> <state_key> <region> <target_dir>
#
# Example:
#   ./scripts/generate_backend.sh iac-ci-state-ab12c deploy us-east-1 infra/deploy/

BUCKET_NAME="${1:?Usage: generate_backend.sh <bucket_name> <state_key> <region> <target_dir>}"
STATE_KEY="${2:?Usage: generate_backend.sh <bucket_name> <state_key> <region> <target_dir>}"
REGION="${3:?Usage: generate_backend.sh <bucket_name> <state_key> <region> <target_dir>}"
TARGET_DIR="${4:?Usage: generate_backend.sh <bucket_name> <state_key> <region> <target_dir>}"

cat > "${TARGET_DIR}/backend.tf" <<EOF
terraform {
  backend "s3" {
    bucket = "${BUCKET_NAME}"
    key    = "${STATE_KEY}/terraform.tfstate"
    region = "${REGION}"
  }
}
EOF

echo "Generated ${TARGET_DIR}/backend.tf (bucket=${BUCKET_NAME}, key=${STATE_KEY}/terraform.tfstate)"
