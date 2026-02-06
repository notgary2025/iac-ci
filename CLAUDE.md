# CLAUDE.md - iac-ci Rewrite / Rearchitecture

## Branch Purpose

This branch (`rearchitect/rewrite-2-2025`) is a **ground-up rewrite and rearchitecture** of the `iac-ci` system -- a serverless CI/CD platform for Infrastructure as Code on AWS. The original codebase is preserved in `.original/` for reference. The rewrite draft spec lives in `drafts/version-3.txt`.

## What iac-ci Does

iac-ci is an alternative to Atlantis for running Terraform/OpenTofu operations (plan, apply, destroy, drift detection) triggered by GitHub PR events. It runs entirely on AWS serverless infrastructure (Lambda, CodeBuild, Step Functions, DynamoDB, S3) with a pay-per-use model.

## Original Code (`.original/`)

The original system uses:

- **Entry points**: `app_*.py` / `main_*.py` files (webhook, lambda, codebuild, pr, check_build, s3)
- **Core library**: `src/iac_ci/` with `common/`, `helper/cloud/aws/`, `helper/resource/`
- **Deployment**: 9 sequentially numbered Terraform modules (S3 buckets, Lambda, DynamoDB, Step Functions, API Gateway, SNS, GitHub params)
- **DynamoDB tables**: `iac-ci-settings` (repo config), `iac-ci-runs` (run records with TTL)
- **Flow**: GitHub webhook -> API Gateway -> Lambda -> Step Function -> (CodeBuild or Lambda executor) -> poll status -> update PR comment

Key characteristics of the original:
- Monolithic handler classes with mixed concerns
- Tightly coupled to specific AWS service patterns
- Webhook-driven (GitHub PR comments like `check tf`, `apply tf`, `destroy tf`)
- Supports TFSec, Infracost, OPA analysis tools
- SOPS encryption for secrets management

## Rewrite Architecture (`drafts/version-3.txt`)

The v3 draft specifies a **job/order model** with explicit tracing and a queue-based execution loop:

### Core Concepts

- **Job**: A single invocation containing multiple orders. Passed as `job_parameters_b64`.
- **Order**: An individual unit of work (e.g., one terraform plan on one folder). Has its own timeout, commands, env_vars, dependencies.
- **Run ID**: Groups all orders in a job execution. Generated or passed in.
- **Queue**: Orders are inserted into DynamoDB (`iac-ci-queue`) and scheduled by a polling loop.
- **Tracing**: Every function accepts `src_trace_id`, generates its own `trace_id`, and writes begin/end events to `iac-ci-events` DynamoDB table.

### Entry Point Flow

```
process_job_and_insert_orders(job_parameters_b64, src_trace_id, run_id, done_endpt)
  -> repackage_job()        # fetch code, merge secrets via SOPS, zip
  -> upload_to_s3()         # store execution artifacts
  -> insert_orders()        # validate, insert each order into DynamoDB queue
  -> init_pr_comment()      # write initial summary to PR
  Returns: run_id, done_endpt, pr_search_tag
```

### Execution Loop (Step Function)

```
schedule_and_load_job(run_id, src_trace_id)
  -> check_queue()
       if failed orders exist -> stop running builds, mark failed_completely, status_update
       elif all orders successful -> status_update(done="successful")
       else -> load_job()
  -> load_job()
       - check for timed-out active jobs
       - for each queued order: fetch secrets, encrypt with SOPS, create temp S3 artifact, trigger execution
       - trigger via run_codebuild() or run_lambda()
  -> wait()
       - sleep 120s if jobs triggered, 20s otherwise
       - loop back to check_queue()
```

### Job Parameters Structure

**Global (job-level)**:
- Git repo URL, PR identifier, github_search_tag
- Git token location (`aws:::ssm:<path>` or `aws:::secretd:<path>`)

**Per-order (required)**:
- `cmds` (list) or `iac_ci_cmds` (e.g., `tf_plan:::tofu:1.9.1`)
- `env_vars`, `timeout`, `git_folder`, `sops`
- S3 location of zip (or derive from git folder)

**Per-order (optional)**:
- `use_lambda`, `ssm_paths`, `secrets_paths`, `queue_id`, `dependencies`, `copy_to_git`, `copy_secrets`

### DynamoDB Schema

**iac-ci-queue** (order records):
- Key: `<run_id>:<job_num>`
- Fields: trigger_id, trace_id, job_name, parameters, queue_id, s3_location, use_lambda, git info, dependencies, status, created_at, last_update, timeout, must_succeed

**iac-ci-events** (trace events):
- Key: `<run_id>:<trace_id>-begun` / `<run_id>:<trace_id>-end`
- Fields: trace_id, src_trace_id, inserted_at, func_name

## Current Rewrite Progress (`src/`)

Three modules have been implemented with abstract base classes and concrete implementations:

### `src/runners/` - Execution backends
- `base.py` - `IaCRunnerBase` abstract interface: `trigger()`, `get()`, `stop()`, `get_log()`
- `lambda_.py` - `LambdaRunner`: Lambda execution with b64 payloads, status tracking, 900s timeout
- `codebuild.py` - `CodeBuildRunner`: CodeBuild with project discovery, load-based selection, dual-source logs (S3 primary, CloudWatch fallback), build polling

### `src/pr_managers/` - PR comment management
- `base.py` - `PRCommentManagerBase` abstract interface with tag block system
- `github.py` - `GitHubPRCommentManager`: GitHub API with focused last-line search, tag format `###search_string### #tag1 #tag2`, retry/rate limiting

### `src/storage/` - S3 storage abstraction
- `base.py` - `StorageBase` abstract interface
- `s3_base.py` - `S3Base`: Full S3 operations with retry logic, encryption, lifecycle policies
- `tmp_bucket.py` - `TmpBucketDB`: Auto-expiring temporary storage (1-day default)
- `stateful_bucket.py` - `StatefulBucketDB`: Persistent artifacts and Terraform state
- `lambda_bucket.py` - `LambdaBucketDB`: Lambda function code storage with versioning

### Not Yet Implemented

Based on the v3 draft, the following core components still need to be built:

- **Job processing**: `process_job_and_insert_orders()`, `insert_orders()`, `repackage_job()`
- **S3 artifact flow**: `upload_to_s3()` with SOPS integration
- **Queue management**: `check_queue()`, `load_job()`, `wait()` loop
- **Execution dispatch**: `run_codebuild()`, `run_lambda()` step function wrappers
- **Tracing system**: `iac-ci-events` DynamoDB write helpers (begin/end per function)
- **PR integration**: `init_pr_comment()`, status update flow
- **Done endpoint**: S3-based completion signaling
- **DynamoDB models**: Queue table schema and operations
- **SOPS encryption**: Secret packaging into execution artifacts

## Test Infrastructure

```
tests/
  unit/              # Mocked unit tests
  api/               # Live GitHub API tests
  runners/           # Runner tests (Docker-based)
  pr_managers/       # PR manager base class tests
  storage/           # Storage unit + integration tests
  integration/       # End-to-end tests
```

Test runners in `scripts/`: `run-all-tests.sh`, `run-unit-tests.sh`, `run-docker-tests.sh`, `run-storage-integ-test.sh`

Docker test image: `Dockerfile-test` (Python 3.11-slim, awscli, pytest with coverage)

## Key Design Principles

1. **Abstract base classes** with swappable implementations (runners, storage, PR managers)
2. **Credential precedence**: constructor args > env vars > boto3 defaults
3. **Retry with backoff** on transient AWS errors
4. **Focused search** for PR comments (last-line only, tag-based matching)
5. **Job/order model** with dependency tracking between orders
6. **Full traceability** via src_trace_id/trace_id event chain in DynamoDB
7. **Explicit queue** in DynamoDB rather than relying solely on Step Function state

## Running Tests

```bash
# Unit tests
pytest tests/unit/ -v

# All tests via Docker
docker build -f Dockerfile-test -t iac-ci-test .
docker run iac-ci-test

# All test scripts
bash scripts/run-all-tests.sh
```

## Dependencies

```
boto3>=1.28.0
botocore>=1.31.0
pytest>=7.4.0
pytest-cov>=4.1.0
requests>=2.31.0
```
