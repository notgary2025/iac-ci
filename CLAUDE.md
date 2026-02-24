# CLAUDE.md — iac-ci

## Project Overview

`iac-ci` is an Infrastructure-as-Code CI/CD system built on AWS. It provides a GitHub webhook-driven workflow for terraform/tofu plan, apply, destroy, drift detection, cost analysis, and pipeline execution.

The IaC-specific layer (command resolution, PR comment formatting, config parsing) sits on top of the `aws-execution-engine` — a separate repo that handles generic command execution. See `../aws-execution-engine/` or the separate `aws-execution-engine` repo.

## Architecture

Two repos work together:
- **aws-execution-engine** — generic execution engine (Lambda, CodeBuild, SSM), owns resource naming (`aws-exe-sys-*`)
- **iac-ci** — IaC-specific layer: webhook parsing, config reading, PR comments, Step Function orchestration

## Deployment Order

1. Deploy `aws-execution-engine` first (creates engine resources)
2. Deploy `iac-ci` second (consumes engine Terraform outputs as variables)

## Repository Layout

```
iac-ci/
├── CLAUDE.md              # this file
├── src/
│   ├── command/           # PR comment parsing
│   ├── common/            # shared models, DynamoDB helpers, GitHub client, SSM
│   ├── config/            # global and folder config parsing
│   ├── confirmation/      # apply/destroy confirmation flow
│   ├── package/           # command resolution and job payload building
│   ├── poll/              # S3 done endpoint polling
│   ├── render/            # order_events reading and PR comment formatting
│   ├── submit/            # engine API submission (SigV4)
│   └── webhook/           # webhook handler and event parsing
├── infra/
│   ├── bootstrap/         # Terraform state bucket
│   └── deploy/            # Lambda functions, Step Function, IAM, DynamoDB
└── tests/
    └── unit/
```

## Resource Naming Conventions

- iac-ci resources: `iac-ci-*` (controlled by `var.project_name`, default "iac-ci")
- Engine resources: `aws-exe-sys-*` (engine owns its naming)
- Engine resource names consumed via Terraform outputs → Lambda env vars

## Engine Integration

iac-ci communicates with the engine via:
- **Lambda invoke**: Direct `boto3.client("lambda").invoke()` to engine's `init_job` Lambda
- **Done endpoint**: Poll `s3://done_bucket/run_id/done`
- **Events**: Query engine's `order_events` DynamoDB table by `trace_id`

Engine ARN and resource names are passed as Terraform variables:
- `var.engine_init_lambda_name`, `var.engine_init_lambda_arn`
- `var.order_events_table_name`, `var.order_events_table_arn`
- `var.done_bucket_name`, `var.done_bucket_arn`

## Environment Variables

Lambda functions receive these env vars:
- `PROJECT_NAME` — iac-ci project name
- `STEP_FUNCTION_ARN` — Step Function ARN
- `SETTINGS_TABLE_NAME` — iac-ci-settings DynamoDB table
- `CONFIRMATIONS_TABLE_NAME` — iac-ci-confirmations DynamoDB table
- `ORDER_EVENTS_TABLE_NAME` — engine order_events table (read-only)
- `DONE_BUCKET_NAME` — engine done S3 bucket (read-only)
- `ENGINE_INIT_LAMBDA_NAME` — engine init_job Lambda function name

## Commands

```bash
# Run unit tests
cd /home/gary/project/repos/temp/iac-ci && python3 -m pytest tests/ -v

# Deploy engine first, then:
cd infra/bootstrap && terraform init && terraform apply
cd infra/deploy && terraform init && terraform apply
```
