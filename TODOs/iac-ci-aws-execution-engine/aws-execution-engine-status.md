# aws-execution-engine: Exhaustive Codebase Analysis

**Date:** 2026-02-18
**Codebase Location:** `/home/gary/project/repos/temp/aws-execution-engine/`
**Cross-Reference:** `/home/gary/project/repos/temp/iac-ci/`

---

## Table of Contents

1. [Component-by-Component Status](#1-component-by-component-status)
2. [Lambda Function Mapping](#2-lambda-function-mapping)
3. [Cross-Account Execution Flow](#3-cross-account-execution-flow)
4. [Integration Points with iac-ci](#4-integration-points-with-iac-ci)
5. [Deployment Process](#5-deployment-process)
6. [IAM Roles](#6-iam-roles)
7. [Docker Image](#7-docker-image)
8. [Configuration](#8-configuration)
9. [DynamoDB Schema](#9-dynamodb-schema)
10. [S3 Bucket Structure](#10-s3-bucket-structure)
11. [Step Functions](#11-step-functions)
12. [Gap Analysis and Known Issues](#12-gap-analysis-and-known-issues)

---

## 1. Component-by-Component Status

### 1.1 `src/common/` -- Shared Libraries

**Status: COMPLETE (with caveats)**

| File | Status | Notes |
|------|--------|-------|
| `models.py` | Complete | `Order`, `Job`, `OrderEvent`, `LockRecord`, `OrderRecord` dataclasses. Backward compat: `use_lambda` boolean maps to `execution_target` string ("lambda"/"codebuild"/"ssm"). `Job` has `from_b64()`/`to_b64()` methods. `EXECUTION_TARGETS = frozenset({"lambda", "codebuild", "ssm"})`. Status constants: `QUEUED`, `RUNNING`, `SUCCEEDED`, `FAILED`, `TIMED_OUT`. `JOB_ORDER_NAME = "_job"`. |
| `dynamodb.py` | Complete (perf issue) | Full CRUD for 3 tables. `retry_on_throttle` decorator with exponential backoff (base 0.1s, max 2s, 5 retries). **ISSUE:** `get_all_orders()` uses `table.scan(FilterExpression=Attr("run_id").eq(run_id))` -- a full table scan. The docstring says "using begins_with on pk" but the code does a scan. No GSI on `run_id`. This becomes expensive at scale. |
| `s3.py` | Complete | `upload_exec_zip`, `generate_callback_presigned_url` (default 7200s expiry), `read_result`, `write_result`, `write_init_trigger`, `write_done_endpoint`, `check_result_exists`. Uses env vars `IAC_CI_INTERNAL_BUCKET` and `IAC_CI_DONE_BUCKET`. |
| `flow.py` | Complete | `generate_flow_id(username, trace_id, flow_label="exec")` -> `"username:trace_id-flow_label"`. `parse_flow_id()` splits back. |
| `trace.py` | Complete | `generate_trace_id()` -> 8-char hex string via `secrets.token_hex(4)`. `create_leg(trace_id)` -> `"trace_id:epoch"`. `parse_leg()` splits. |
| `bundler.py` | Complete | `OrderBundler` dataclass merges `env_vars`, `ssm_values`, `secret_values`, `callback_url`, and engine introspection fields (`TRACE_ID`, `RUN_ID`, `ORDER_ID`, `ORDER_NUM`, `FLOW_ID`). `build_env()` returns merged dict. `repackage()` delegates to `sops.repackage_order()`, writes `secrets.src` manifest. |
| `sops.py` | Complete (critical gap) | `_generate_age_key()` returns `(public_key, key_file_path)` but does NOT return/persist the private key content. `encrypt_env()`, `decrypt_env()`, `repackage_order()` all work. **CRITICAL GAP:** The age private key is generated in-memory during `init_job` Lambda and lost when the Lambda exits. Workers cannot decrypt SOPS bundles. See `TODO/sops-key-ssm-storage.md`. |
| `code_source.py` | Complete | `fetch_ssm_values`, `fetch_secret_values`, `clone_repo` (**hardcodes** `https://github.com/` URL), `extract_folder` (copies subfolder, excludes `.git`), `group_git_orders` (groups by `repo:commit_hash`), `fetch_code_s3`, `zip_directory`. |
| `vcs/base.py` | Complete | ABC `VcsProvider`: `create_comment`, `update_comment`, `delete_comment`, `find_comment_by_tag`, `get_comments`. No `verify_webhook` method (differs from iac-ci `engine/CLAUDE.md` which lists it in the ABC). |
| `vcs/github.py` | Complete | `GitHubProvider` with pagination, Bearer token auth. All CRUD operations against `https://api.github.com`. |
| `vcs/helper.py` | Complete | `VcsHelper` facade: provider factory (only "github" supported), `search_comments` (last-line tag block), `upsert_comment` (create or update), `format_tags`, `has_tag_block_at_last_line`. Tag format: `###search_str### #tag1 #tag2` at last line of comment body. |

**Unit Test Coverage:** 13 test files cover all common modules -- `test_models.py`, `test_dynamodb.py`, `test_s3.py`, `test_flow.py`, `test_trace.py`, `test_bundler.py`, `test_sops.py`, `test_vcs_github.py`, `test_vcs_helper.py`. All tests use `moto[all]>=5.0.0` for AWS mocking and `responses>=0.25.0` for HTTP mocking.

### 1.2 `src/init_job/` -- Job Initialization Lambda

**Status: COMPLETE**

| File | Status | Notes |
|------|--------|-------|
| `handler.py` | Complete | Lambda entrypoint. `_normalize_event()` handles SNS (unwraps `Records[0].Sns.Message`), API Gateway (parses `body`, checks `isBase64Encoded`), and direct invocation. `process_job_and_insert_orders()` orchestrates: validate -> repackage -> upload -> insert -> pr_comment -> write_init_trigger. Returns `{status, run_id, trace_id, flow_id, done_endpt, pr_search_tag, init_pr_comment}`. |
| `validate.py` | Complete | `validate_orders()`: checks `cmds` exists/non-empty, `timeout` present/positive, `execution_target` in `EXECUTION_TARGETS`, code source (`s3_location` or `git_repo` + `git_token_location`). Fail-fast on first error. |
| `repackage.py` | Complete | `repackage_orders()`: groups git orders by `(repo, commit_hash)`, clones once per group, processes each order via `_process_order` (fetch SSM/secret creds, `OrderBundler`, zip). Returns list of `{order_num, order_name, zip_path, callback_url, code_dir}`. |
| `upload.py` | Complete | `upload_orders()`: iterates repackaged orders, calls `s3_ops.upload_exec_zip()`. |
| `insert.py` | Complete | `insert_orders()`: inserts each order into DynamoDB (`pk: run_id:order_num`), builds `git_b64` for git-sourced orders, writes `job_started` event with `JOB_ORDER_NAME = "_job"`. TTL = `created_at + 86400` (1 day). |
| `pr_comment.py` | Complete (token issue) | `_build_comment_body()` formats order summary with tree characters. `init_pr_comment()` uses `VcsHelper.upsert_comment()`. **ISSUE:** Token retrieved via `getattr(job, "_git_token", "")` -- this is a placeholder. The `_git_token` attribute is set during `repackage` when the token is fetched from SSM, but it's stored as a private attribute on the job object, not a proper field. |

**Unit Test Coverage:** 6 test files -- `test_handler.py`, `test_validate.py`, `test_repackage.py`, `test_upload.py`, `test_insert.py`, `test_pr_comment.py`.

### 1.3 `src/orchestrator/` -- Order Execution Orchestrator Lambda

**Status: COMPLETE**

| File | Status | Notes |
|------|--------|-------|
| `handler.py` | Complete | Lambda entrypoint. Parses `run_id` from S3 key via regex (`tmp/callbacks/runs/([^/]+)/`). `execute_orders()`: read_state -> evaluate -> mark failed_deps -> dispatch ready -> re-read state -> check_and_finalize. Lock acquired before `execute_orders`, released on error. Returns `{status: "finalized"/"in_progress"/"skipped"}`. |
| `read_state.py` | Complete | `read_state()`: queries all orders (via scan), checks S3 for `result.json` on RUNNING orders, updates DynamoDB status + writes `order_event` on new results. Only checks RUNNING orders, ignores QUEUED. |
| `evaluate.py` | Complete | `evaluate_orders()`: classifies QUEUED orders into `ready`/`failed_deps`/`waiting` based on dependency graph. `must_succeed=False` with failed deps -> order is ready (not blocked). `TIMED_OUT` deps also fail dependents. |
| `dispatch.py` | Complete | `dispatch_orders()`: parallel dispatch via `ThreadPoolExecutor(max_workers=10)`. Three dispatch paths: `_dispatch_lambda` (async `lambda.invoke(InvocationType='Event')`), `_dispatch_codebuild` (start_build with env overrides for S3_LOCATION/INTERNAL_BUCKET), `_dispatch_ssm` (send_command with Targets/InstanceIds). `_start_watchdog()` starts Step Function execution per order. Updates status to RUNNING, writes "dispatched" event. Env vars: `IAC_CI_WORKER_LAMBDA`, `IAC_CI_CODEBUILD_PROJECT`, `IAC_CI_WATCHDOG_SFN`, `IAC_CI_SSM_DOCUMENT`. |
| `lock.py` | Complete | Thin wrapper: `acquire(run_id, orchestrator_id, timeout, flow_id, trace_id)` -> bool, `release(run_id)`. |
| `finalize.py` | Complete | `_resolve_job_status()`: `timed_out > failed > succeeded` priority. `_build_summary()`: counts per status. `check_and_finalize()`: if all terminal -> write `job_completed` event + done endpoint + release lock; else release lock only. **NOTE:** No PR comment update in finalize code (architecture docs mention it but implementation does not include it). |

**Unit Test Coverage:** 5 test files -- `test_orchestrator_lock.py`, `test_read_state.py`, `test_evaluate.py`, `test_dispatch.py`, `test_finalize.py`.

### 1.4 `src/watchdog_check/` -- Timeout Safety Net Lambda

**Status: COMPLETE**

| File | Status | Notes |
|------|--------|-------|
| `handler.py` | Complete | Checks if `result.json` exists in S3. If exists -> `{done: True}`. If timeout exceeded (current_time > start_time + timeout) -> writes `timed_out` result.json -> `{done: True}`. Otherwise -> `{done: False}`. |

**Unit Test Coverage:** 1 test file -- `test_watchdog.py`.

### 1.5 `src/worker/` -- Dual-Purpose Worker (Lambda + CodeBuild)

**Status: COMPLETE (with SOPS gap)**

| File | Status | Notes |
|------|--------|-------|
| `handler.py` | Complete | Lambda entrypoint. Extracts `s3_location`, `internal_bucket` from event. Calls `run()`. |
| `run.py` | Complete (SOPS gap) | `_download_and_extract()`: fetches exec.zip from S3, extracts. `_decrypt_and_load_env()`: checks for `SOPS_AGE_KEY` or `SOPS_AGE_KEY_FILE` env vars -- **neither is set**, so SOPS decryption will fail. `_setup_events_dir()`: creates `/var/tmp/share/{trace_id}/events/`, sets `IAC_CI_EVENTS_DIR` env var. `_collect_and_write_events()`: reads JSON files from events dir, writes to DynamoDB `order_events` table. Handles malformed JSON, non-dict JSON, missing `event_type`/`status` fields (uses filename stem / "info" as fallbacks). DynamoDB errors are caught and logged, not re-raised. `_execute_commands()`: uses `subprocess.Popen` with `shell=True`, `stderr=subprocess.STDOUT`. Timeout via `process.wait(timeout=timeout)`. `run()` orchestrates all steps. |
| `callback.py` | Complete | `send_callback()`: PUT to presigned URL with retry (3 retries, 2s delay). Returns True/False. |
| `entrypoint.sh` | Complete | Single line: `python -m src.worker.run`. Used as CodeBuild CMD. |

**Unit Test Coverage:** 2 test files -- `test_worker_run.py`, `test_worker_callback.py`.

### 1.6 `src/ssm_config/` -- SSM Configuration Entry Point Lambda

**Status: COMPLETE**

| File | Status | Notes |
|------|--------|-------|
| `handler.py` | Complete | Lambda entrypoint for POST /ssm. `_normalize_event()` same pattern as init_job. `process_ssm_job()`: validate -> repackage (no SOPS) -> upload -> insert -> write_init_trigger. No PR comment step. |
| `validate.py` | Complete | `validate_ssm_orders()`: checks `cmds`, `timeout`, `ssm_targets` (must have `instance_ids` or `tags`). No code source requirement (code is optional for SSM orders). |
| `models.py` | Complete | `SsmOrder`, `SsmJob` dataclasses. `flow_label` defaults to `"ssm"`. `from_b64()`/`to_b64()`. SSM targets support both `instance_ids` (list of strings) and `tags` (dict). |
| `repackage.py` | Complete | `repackage_ssm_orders()`: groups git orders, uses `OrderBundler.build_env()` (NOT `repackage()`/SOPS), writes `cmds.json` + `env_vars.json`. Handles commands-only orders (no code source). |
| `insert.py` | Complete | `insert_ssm_orders()`: `execution_target` always `"ssm"`, stores `ssm_targets` and `env_dict` in DynamoDB. |

**Unit Test Coverage:** 3 test files -- `test_ssm_config_handler.py`, `test_ssm_config_validate.py`, `test_ssm_config_models.py`.

---

## 2. Lambda Function Mapping

### 2.1 Function Definitions (from `infra/02-deploy/lambdas.tf`)

| Function Name | Handler | Timeout | Memory | IAM Role | Purpose |
|---------------|---------|---------|--------|----------|---------|
| `iac-ci-init-job` | `src.init_job.handler.handler` | 300s | 512 MB | `iac-ci-init-job` | Receives jobs, validates, repackages, inserts to DynamoDB |
| `iac-ci-orchestrator` | `src.orchestrator.handler.handler` | 600s | 512 MB | `iac-ci-orchestrator` | S3-triggered, evaluates deps, dispatches workers |
| `iac-ci-watchdog-check` | `src.watchdog_check.handler.handler` | 60s | 256 MB | `iac-ci-watchdog-check` | Step Function task, checks result.json / writes timed_out |
| `iac-ci-worker` | `src.worker.handler.handler` | 600s | 1024 MB | `iac-ci-worker` | Executes commands, writes callback |
| `iac-ci-ssm-config` | `src.ssm_config.handler.handler` | 300s | 512 MB | `iac-ci-ssm-config` | SSM job entry point, packages + inserts orders |

All 5 Lambda functions use the **same Docker image** (`local.image_uri = "${var.ecr_repo}:${var.image_tag}"`) with different `image_config.command` overrides.

### 2.2 Shared Environment Variables (all Lambdas)

```hcl
lambda_env = {
  IAC_CI_ORDERS_TABLE       = aws_dynamodb_table.orders.name
  IAC_CI_ORDER_EVENTS_TABLE = aws_dynamodb_table.order_events.name
  IAC_CI_LOCKS_TABLE        = aws_dynamodb_table.orchestrator_locks.name
  IAC_CI_INTERNAL_BUCKET    = aws_s3_bucket.internal.id
  IAC_CI_DONE_BUCKET        = aws_s3_bucket.done.id
}
```

### 2.3 Orchestrator-Specific Environment Variables

```hcl
IAC_CI_WORKER_LAMBDA     = "iac-ci-worker"
IAC_CI_CODEBUILD_PROJECT = aws_codebuild_project.worker.name
IAC_CI_WATCHDOG_SFN      = aws_sfn_state_machine.watchdog.arn
IAC_CI_SSM_DOCUMENT      = aws_ssm_document.run_commands.name
```

### 2.4 API Gateway Routes (from `infra/02-deploy/api_gateway.tf`)

| Route | Target Lambda | Auth |
|-------|---------------|------|
| `POST /init` | `iac-ci-init-job` | None |
| `POST /ssm` | `iac-ci-ssm-config` | None |

API Gateway is HTTP API (`aws_apigatewayv2_api` with `protocol_type = "HTTP"`), auto-deploy to `$default` stage.

**NOTE:** `init_job` also has a Lambda Function URL (`aws_lambda_function_url.init_job` with `authorization_type = "NONE"`). This provides a second invocation path outside API Gateway.

### 2.5 S3 Trigger (from `infra/02-deploy/s3_notifications.tf`)

```hcl
# Internal bucket -> orchestrator Lambda
events        = ["s3:ObjectCreated:*"]
filter_prefix = "tmp/callbacks/runs/"
filter_suffix = "result.json"
```

---

## 3. Cross-Account Execution Flow

### 3.1 Credential Flow

```
init_job Lambda (repackage step):
  1. Fetch SSM parameters (ssm_paths from order)
  2. Fetch Secrets Manager values (secret_manager_paths from order)
  3. Merge with env_vars, callback_url, engine introspection fields
  4. Encrypt all via SOPS/age into env_vars.env
  5. Write secrets.src manifest
  6. Zip into exec.zip
  7. Upload to S3: tmp/exec/<run_id>/<order_num>/exec.zip

Worker (Lambda or CodeBuild):
  1. Download exec.zip from S3
  2. Decrypt SOPS bundle -> env vars (INCLUDING target account AWS_* creds)
  3. Execute commands with those env vars
  4. PUT result.json to presigned callback URL (no AWS creds needed)
```

### 3.2 Key Design Properties

- **No IAM role assumption at worker level.** The target account's temporary credentials are fetched from SSM/Secrets Manager during the `repackage` step, encrypted into the SOPS bundle, and unpacked as env vars at execution time.
- **Worker has zero AWS context.** It uses the presigned S3 PUT URL for callbacks. The only AWS permissions the worker Lambda/CodeBuild role needs are: S3 GetObject on `tmp/exec/*` (to download exec.zip) and DynamoDB PutItem on order_events (for subprocess event collection).
- **Presigned URL expiry:** Default 7200 seconds (2 hours), configurable via `presign_expiry` in job parameters.

### 3.3 SOPS Encryption Details (from `src/common/sops.py`)

- Uses `age` encryption (not AWS KMS)
- `_generate_age_key()` calls `age-keygen` subprocess, parses output
- `encrypt_env()` writes env dict to temp file, encrypts with `sops --encrypt --age <public_key>`
- `decrypt_env()` requires `SOPS_AGE_KEY_FILE` env var pointing to private key file
- `repackage_order()` orchestrates: encrypt -> write `env_vars.env` -> write `secrets.src` manifest

**CRITICAL GAP:** The age private key is generated in `init_job` Lambda memory and never persisted. Workers cannot decrypt. See Section 12.

---

## 4. Integration Points with iac-ci

### 4.1 Repo Relationship

The `aws-execution-engine` repo is a standalone copy of what lives under `iac-ci/engine/`. The iac-ci project-level `CLAUDE.md` (at `/home/gary/project/repos/temp/iac-ci/CLAUDE.md`) states:

> "The core is `aws-exec-engine`: a generic, event-driven AWS execution system for arbitrary commands. It lives under `engine/` and is intentionally decoupled from IaC concerns -- it may move to its own repo in the future."

The engine's `CLAUDE.md` in the iac-ci repo (`/home/gary/project/repos/temp/iac-ci/engine/CLAUDE.md`) still references `process_webhook` as the init_job Lambda name, while the standalone repo uses `init_job`. This naming divergence should be reconciled.

### 4.2 Integration Contract: iac-ci -> Engine

Per `iac-ci/docs/DESIGN.md`, iac-ci submits jobs to the engine via:

1. **`SubmitToEngine` Lambda** in iac-ci POSTs `job_parameters_b64` to the engine's API Gateway (`POST /init`)
2. **Payload:** Base64-encoded `JobPayload` matching `engine/docs/VARIABLES.md` schema
3. **Authentication:** HMAC-SHA256 signature with `engine_webhook_secret` from `iac-ci-settings` DynamoDB. **NOTE:** The engine's `init_job` handler does NOT currently validate any HMAC signature. The API Gateway has `authorization_type = "NONE"`. This is a security gap.

### 4.3 Integration Contract: Engine -> iac-ci

1. **Done endpoint:** Engine writes `s3://<done-bucket>/<run_id>/done` with `{status, summary}`. iac-ci's `PollForDone` Lambda polls this via `S3 head_object`.
2. **Order events:** Engine writes structured events to `order_events` DynamoDB table. iac-ci's `RenderPR` Lambda reads these events by `trace_id` to format PR comments.
3. **PR comments:** Engine posts initial PR comment (via init_job's `pr_comment.py`). iac-ci posts the final rendered comment with IaC-specific formatting.

### 4.4 Shared DynamoDB Tables

The engine and iac-ci share the `order_events` table:
- **Engine writes:** `job_started`, `dispatched`, `order_completed`, `job_completed` events, plus subprocess events from worker
- **iac-ci reads:** All events for a `trace_id` to render PR comments (via `event_reader.py` in iac-ci)

The `orders` table is engine-internal. iac-ci does not read or write to it directly.

### 4.5 Subprocess Event Convention

Per `iac-ci/docs/DESIGN.md`, commands write structured JSON event files to `/var/tmp/share/{trace_id}/events/`. The engine's worker (`_collect_and_write_events()` in `src/worker/run.py`) reads these and writes them to `order_events`. Event types include: `tf_plan`, `tf_fmt`, `tf_validate`, `tfsec`, `infracost`, `drift`, `cost_report`.

The engine's `_collect_and_write_events()` function:
- Reads `*.json` files from the events directory (sorted alphabetically)
- Extracts `event_type` (falls back to filename stem) and `status` (falls back to `"info"`)
- Passes remaining fields as `extra_fields`
- Catches and logs DynamoDB errors without re-raising

### 4.6 Naming Discrepancies Between Repos

| Concept | aws-execution-engine | iac-ci/engine/ docs |
|---------|---------------------|---------------------|
| Init Lambda name | `init_job` | `process_webhook` |
| Init module path | `src/init_job/` | `src/process_webhook/` |
| API route | `POST /init` | `POST /webhook` |
| VCS base class methods | No `verify_webhook` | Lists `verify_webhook` in ABC |

The standalone repo has evolved beyond what the iac-ci engine docs describe.

---

## 5. Deployment Process

### 5.1 GitHub Actions Workflows

**`deploy.yml`** (`workflow_dispatch` triggered):

| Step | Description | Terraform Dir |
|------|-------------|---------------|
| 1. Bootstrap | Create S3 state bucket (local TF state) | `infra/00-bootstrap/` |
| 2. ECR | Create ECR repo (state in bucket) | `infra/01-ecr/` |
| 3. Build+Push | Docker build + push to ECR (`:sha` + `:latest` tags) | N/A |
| 4. Deploy | All AWS resources (state in bucket) | `infra/02-deploy/` |
| 5. Smoke Tests | Verify all resources exist | `tests/smoke/test_deploy.sh` |
| 6. Archive | Zip TF code + state refs for teardown | N/A |

Inputs:
- `aws_region` (required, default `us-east-1`)
- `state_bucket_name` (optional, auto-generated via `scripts/generate_bucket_name.sh`)

Secrets required: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`

**`test.yml`** (push/PR triggered):

| Job | Dependencies | What it does |
|-----|-------------|--------------|
| `unit-tests` | None | Builds `docker/Dockerfile.test`, runs all 26 unit test files in 5 groups |
| `terraform-validate` | `unit-tests` | `terraform init && validate && fmt -check` for all 3 infra stages |
| `script-tests` | `terraform-validate` | Tests all 3 shell scripts + validates YAML syntax of both workflows |
| `integration-tests` | `script-tests` | Runs 4 integration test files via Docker |

**`claude.yaml`** (issue/PR comment triggered):
- Triggers on `@claude` mentions in issues, PRs, and review comments
- Uses `anthropics/claude-code-action@v1`

### 5.2 Terraform Stages

**Stage 00-bootstrap** (`infra/00-bootstrap/`):
- Local TF state (not stored remotely)
- Creates S3 bucket with versioning, encryption, public access block
- Variables: `state_bucket_name`, `aws_region`

**Stage 01-ecr** (`infra/01-ecr/`):
- State in `s3://<bucket>/ecr/terraform.tfstate`
- Creates ECR repository "iac-ci" with scan-on-push, lifecycle (keep last 10 images)
- Variables: `aws_region`

**Stage 02-deploy** (`infra/02-deploy/`):
- State in `s3://<bucket>/deploy/terraform.tfstate`
- Variables: `image_tag`, `ecr_repo`, `aws_region`
- Creates all AWS resources (see section 2)

### 5.3 Helper Scripts

| Script | Purpose | Usage |
|--------|---------|-------|
| `scripts/generate_backend.sh` | Generates `backend.tf` for a TF stage | `generate_backend.sh <bucket> <stage_key> <region>` |
| `scripts/generate_tfvars.sh` | Generates `terraform.tfvars` for 02-deploy | `generate_tfvars.sh <ecr_url> <image_tag> <region>` |
| `scripts/generate_bucket_name.sh` | Generates state bucket name | Reads `IAC_CI_STATE_BUCKET` env or generates `iac-ci-state-<5hex>` |

### 5.4 Smoke Test (`tests/smoke/test_deploy.sh`)

Verifies 12 resources post-deploy:
1. API Gateway responds (expects 4xx, not 5xx)
2-5. Four Lambda functions exist
6-8. Three DynamoDB tables exist
9-10. Two S3 buckets exist
11. Step Function exists
12. S3 notification configured on internal bucket

**NOTE:** The smoke test does NOT check for `iac-ci-ssm-config` Lambda. It only checks 4 Lambdas, missing the 5th (ssm_config). This is a test gap.

---

## 6. IAM Roles

### 6.1 Role Summary (from `infra/02-deploy/iam.tf`)

| Role | Service | Key Permissions |
|------|---------|-----------------|
| `iac-ci-init-job` | Lambda | DynamoDB (PutItem/GetItem/Query on orders + events), S3 (PutObject/GetObject on internal), SSM (GetParameter on `*`), Secrets Manager (GetSecretValue on `*`), Lambda (InvokeFunction on `iac-ci-*`) |
| `iac-ci-orchestrator` | Lambda | DynamoDB (full CRUD on all 3 tables + events GSI), S3 (Get/Put on internal + done), Lambda (InvokeFunction on worker), CodeBuild (StartBuild on worker project), Step Functions (StartExecution on watchdog), SSM (SendCommand on document + instances) |
| `iac-ci-watchdog-check` | Lambda | S3 (Get/Put on `internal/tmp/callbacks/runs/*` only) |
| `iac-ci-worker` | Lambda | S3 (GetObject on `internal/tmp/exec/*`), DynamoDB (PutItem on order_events only) |
| `iac-ci-codebuild` | CodeBuild | ECR (auth + pull), S3 (GetObject on `internal/tmp/exec/*`), DynamoDB (PutItem on order_events), CloudWatch Logs |
| `iac-ci-ssm-config` | Lambda | DynamoDB (PutItem/GetItem/Query on orders + events), S3 (PutObject/GetObject on internal), SSM (GetParameter on `*`), Secrets Manager (GetSecretValue on `*`) |
| `iac-ci-sfn-role` | Step Functions | Lambda (InvokeFunction on watchdog_check) |

### 6.2 Security Observations

- **init_job and ssm_config have broad SSM/Secrets Manager access** (`Resource = "arn:aws:ssm:*:*:parameter/*"` and `"arn:aws:secretsmanager:*:*:secret:*"`). This is intentional -- they fetch arbitrary credentials specified in job payloads.
- **Worker role is minimal** -- only S3 GetObject on exec prefix and DynamoDB PutItem on events. It cannot write to orders table or callbacks bucket. Callbacks go through presigned URLs.
- **CodeBuild role mirrors worker role** plus ECR pull permissions.
- **orchestrator has SSM SendCommand** scoped to the SSM document + all EC2 instances. Instance-level scoping would require knowing target instance IDs at deploy time.
- **No API Gateway auth** -- both `POST /init` and `POST /ssm` have no authorization. The iac-ci DESIGN.md mentions HMAC validation but the engine does not implement it.
- **init_job has Lambda InvokeFunction on `iac-ci-*`** -- this seems broader than needed. The init_job Lambda does not invoke other Lambdas directly.

### 6.3 DynamoDB Scan Permission Note

The orchestrator role has `dynamodb:Query` but `get_all_orders()` uses `scan()`. DynamoDB Scan requires different IAM permissions -- specifically `dynamodb:Scan` is implicitly included when using the `dynamodb:*` or `dynamodb:GetItem` + `dynamodb:Scan` combination. However, the IAM policy lists `Query` not `Scan`. The fact that it works with moto in tests does not guarantee it works in production.

**Wait -- looking more carefully:** The policy lists `"dynamodb:PutItem", "dynamodb:GetItem", "dynamodb:Query", "dynamodb:UpdateItem", "dynamodb:DeleteItem"`. DynamoDB Scan is NOT in this list. This means `get_all_orders()` (which uses `table.scan()`) would fail with `AccessDeniedException` in production for the orchestrator role.

**This is a bug.** Either:
1. Add `dynamodb:Scan` to orchestrator's permissions, OR
2. Fix `get_all_orders()` to use `query()` with begins_with on the hash key (but the orders table has no sort key, so begins_with won't work on PK alone -- would need a GSI on `run_id`)

---

## 7. Docker Image

### 7.1 Production Image (`docker/Dockerfile`)

```dockerfile
FROM public.ecr.aws/lambda/python:3.14
```

System dependencies installed: `jq`, `curl`, `git`, `tar`, `gzip`
External tools:
- **sops** v3.9.4 (linux/amd64 binary from GitHub releases)
- **age** v1.2.1 (linux/amd64 binary from GitHub releases, includes `age-keygen`)

Python dependencies: `boto3>=1.34.0`, `requests>=2.31.0`

Source layout in container:
- `${LAMBDA_TASK_ROOT}/src/` -- all Python source
- `/entrypoint.sh` -- symlink to `src/worker/entrypoint.sh`

Default CMD: `["src.worker.handler.handler"]` (overridden per Lambda via `image_config.command`)

### 7.2 Test Image (`docker/Dockerfile.test`)

```dockerfile
FROM public.ecr.aws/lambda/python:3.14
```

Installs both `requirements.txt` and `requirements-test.txt`.
Copies `src/` and `tests/` into container.
Entrypoint: `python3 -m pytest`
Default CMD: `tests/unit/ -v`

**NOTE:** The test image does NOT install `sops`, `age`, `git`, or other system tools. Tests that depend on these (e.g., `test_sops.py` tests that actually call sops subprocess) would fail in the test Docker. These tests likely use mocks for the subprocess calls.

### 7.3 CodeBuild Configuration (from `infra/02-deploy/codebuild.tf`)

```hcl
environment {
  compute_type                = "BUILD_GENERAL1_SMALL"
  image                       = local.image_uri  # same Docker image
  type                        = "LINUX_CONTAINER"
  privileged_mode             = false
  image_pull_credentials_type = "SERVICE_ROLE"
}

source {
  type      = "NO_SOURCE"
  buildspec = "version: 0.2\nphases:\n  build:\n    commands:\n      - /entrypoint.sh\n"
}
```

CodeBuild uses the same Docker image with an inline buildspec that runs `/entrypoint.sh` (which calls `python -m src.worker.run`). The S3 location and internal bucket are passed as CodeBuild environment variable overrides during dispatch.

---

## 8. Configuration

### 8.1 Environment Variables

**Used across all modules (set by Terraform):**

| Variable | Source | Used By |
|----------|--------|---------|
| `IAC_CI_ORDERS_TABLE` | DynamoDB table name | dynamodb.py |
| `IAC_CI_ORDER_EVENTS_TABLE` | DynamoDB table name | dynamodb.py |
| `IAC_CI_LOCKS_TABLE` | DynamoDB table name | dynamodb.py |
| `IAC_CI_INTERNAL_BUCKET` | S3 bucket name | s3.py, worker dispatch |
| `IAC_CI_DONE_BUCKET` | S3 bucket name | s3.py |

**Orchestrator-only:**

| Variable | Source | Used By |
|----------|--------|---------|
| `IAC_CI_WORKER_LAMBDA` | Lambda function name | dispatch.py |
| `IAC_CI_CODEBUILD_PROJECT` | CodeBuild project name | dispatch.py |
| `IAC_CI_WATCHDOG_SFN` | Step Function ARN | dispatch.py |
| `IAC_CI_SSM_DOCUMENT` | SSM Document name | dispatch.py |

**Worker-set at runtime:**

| Variable | Set By | Purpose |
|----------|--------|---------|
| `IAC_CI_EVENTS_DIR` | worker/run.py | Path for subprocess event JSON files |
| `SOPS_AGE_KEY` | Should be set by decrypt step | SOPS decryption key (NOT CURRENTLY SET -- gap) |
| `SOPS_AGE_KEY_FILE` | Should be set by decrypt step | Path to SOPS key file (NOT CURRENTLY SET -- gap) |

### 8.2 Job Parameters Schema (from `docs/VARIABLES.md`)

**Global (Job-Level):**

| Field | Required | Type | Default |
|-------|----------|------|---------|
| `git_repo` | Yes* | string | - |
| `pr_number` | Yes* | int | - |
| `git_token_location` | Yes* | string | `aws:::ssm:<path>` or `aws:::secretd:<path>` |
| `username` | Yes | string | - |
| `flow_label` | No | string | `"exec"` |
| `pr_comment_search_tag` | No | string | auto-generated |
| `presign_expiry` | No | int | 7200 |
| `job_timeout` | No | int | 3600 |

*Required for PR comment functionality; job can run without.

**Per-Order:**

| Field | Required | Type | Default |
|-------|----------|------|---------|
| `cmds` | Yes | list[str] | - |
| `timeout` | Yes | int | - |
| `order_name` | No | string | derived |
| `execution_target` | No | string | `"codebuild"` |
| `use_lambda` | No | bool | `False` (backward compat) |
| `s3_location` | No* | string | - |
| `git_repo` | No* | string | inherits global |
| `git_folder` | No | string | - |
| `env_vars` | No | dict | `{}` |
| `ssm_paths` | No | list[str] | `[]` |
| `secret_manager_paths` | No | list[str] | `[]` |
| `sops_key` | No | string | auto-generated age key |
| `queue_id` | No | string | auto-incremented |
| `dependencies` | No | list[str] | `[]` |
| `must_succeed` | No | bool | `True` |

*Either `s3_location` or `git_repo` + `git_token_location` required for code source.

**SSM-specific fields** (POST /ssm):

| Field | Required | Type | Notes |
|-------|----------|------|-------|
| `ssm_targets` | Yes | dict | Must have `instance_ids` (list) or `tags` (dict) |
| Code source | No | - | Optional for SSM orders |

---

## 9. DynamoDB Schema

### 9.1 Orders Table

**Table Name:** `iac-ci-orders`
**Key:** `pk` (String, HASH) -- format: `<run_id>:<order_num>`
**TTL:** `ttl` attribute, 1 day
**Billing:** PAY_PER_REQUEST

**Fields stored:**
```
pk, run_id, order_num, order_name, status, cmds, timeout,
trace_id, flow_id, queue_id, dependencies, must_succeed,
use_lambda, execution_target, s3_location, callback_url,
git_b64, ssm_targets, env_dict, created_at, last_update, ttl,
execution_id, step_function_arn
```

**ISSUE: No GSI on `run_id`.** The `get_all_orders(run_id)` function must scan the entire table and filter. The table is HASH-only (no range key), so `begins_with` on `pk` is not possible with a Query operation. A GSI with `run_id` as HASH key and `order_num` as SORT key would fix this.

### 9.2 Order Events Table

**Table Name:** `iac-ci-order-events`
**TTL:** `ttl` attribute, 90 days
**Billing:** PAY_PER_REQUEST

**CRITICAL SCHEMA MISMATCH:**
- **Terraform definition** (`dynamodb.tf` line 20): `hash_key = "pk"`, `range_key = "sk"`
- **Python code** (`dynamodb.py` line 157+): Uses `trace_id` as the hash key, `sk` as the sort key
- **All test fixtures** (10 test files): Create the table with `trace_id` as HASH, `sk` as RANGE

This means the **Terraform will create the table with `pk` as the hash key**, but the Python code will query against `trace_id`. DynamoDB `Key` operations would fail because `trace_id` is not the hash key in the deployed table.

The GSI is defined correctly in Terraform:
```hcl
global_secondary_index {
  name            = "order_name_index"
  hash_key        = "order_name"
  range_key       = "epoch"
  projection_type = "ALL"
}
```

**SK Format:** `<order_name>:<epoch>` (e.g., `deploy-vpc:1708099200`)

**Fields stored:**
```
trace_id, sk, order_name, epoch, event_type, status,
flow_id, run_id, extra_fields, ttl
```

**Event types:**
- `job_started` (order_name: `_job`)
- `dispatched` (per order)
- `order_completed` (per order, from read_state)
- `job_completed` (order_name: `_job`, from finalize)
- Subprocess events: `tf_plan`, `tf_apply`, `tfsec`, `infracost`, etc. (from worker)

### 9.3 Orchestrator Locks Table

**Table Name:** `iac-ci-locks`
**Key:** `pk` (String, HASH) -- format: `lock:<run_id>`
**TTL:** `ttl` attribute
**Billing:** PAY_PER_REQUEST

**Fields stored:**
```
pk, run_id, orchestrator_id, status ("active"/"completed"),
acquired_at, ttl, flow_id, trace_id
```

**Lock mechanism:** DynamoDB conditional put with `ConditionExpression=Attr("pk").not_exists() | Attr("status").eq("completed")`. This means:
- If no lock exists -> acquire
- If lock exists with `status=completed` -> re-acquire (previous orchestrator finished)
- If lock exists with `status=active` -> fail (another orchestrator is running)

---

## 10. S3 Bucket Structure

### 10.1 Internal Bucket

**Name:** `iac-ci-internal-<hash>` (hash = `substr(sha256(workspace + region), 0, 5)`)
**Lifecycle:** 1 day expiration
**Encryption:** AES256 SSE
**Public access:** Blocked

**Key layout:**
```
tmp/
  exec/
    <run_id>/
      <order_num>/
        exec.zip              # Uploaded by init_job/ssm_config
  callbacks/runs/
    <run_id>/
      0000/
        result.json           # Init trigger (written by init_job)
      <order_num>/
        result.json           # Worker callback (written by presigned PUT)
                              # OR watchdog timed_out (written by watchdog_check)
```

**S3 notification:** `s3:ObjectCreated:*` on `tmp/callbacks/runs/` prefix, `result.json` suffix -> orchestrator Lambda.

### 10.2 Done Bucket

**Name:** `iac-ci-done-<hash>`
**Lifecycle:** 1 day expiration
**Encryption:** AES256 SSE
**Public access:** Blocked

**Key layout:**
```
<run_id>/
  done                        # Written by orchestrator finalize
```

**Done endpoint content:**
```json
{
  "status": "succeeded|failed|timed_out",
  "summary": {
    "succeeded": 2,
    "failed": 1,
    "timed_out": 0
  }
}
```

### 10.3 State Bucket (from 00-bootstrap)

**Name:** User-provided or `iac-ci-state-<5hex>`
**Versioning:** Enabled
**Encryption:** AES256 SSE
**Public access:** Blocked
**Lifecycle:** None (permanent)

**Key layout:**
```
ecr/terraform.tfstate
deploy/terraform.tfstate
archive/iac-ci-teardown-<sha>.zip
```

---

## 11. Step Functions

### 11.1 Watchdog State Machine (from `infra/02-deploy/step_functions.tf`)

**Name:** `iac-ci-watchdog`
**Role:** `iac-ci-sfn-role` (only permission: invoke `iac-ci-watchdog-check` Lambda)

**State machine definition:**

```
StartAt: CheckResult
States:
  CheckResult -> Task (watchdog_check Lambda) -> IsDone
  IsDone -> Choice:
    if $.done == true -> Succeed
    default -> WaitStep
  WaitStep -> Wait 60s -> CheckResult
  Succeed -> End
```

**Execution lifecycle:**
1. Started by orchestrator's `_start_watchdog()` during dispatch
2. Input: `{run_id, order_num, timeout, start_time, internal_bucket}`
3. Polls every 60 seconds
4. Watchdog Lambda checks:
   - If `result.json` exists -> `{done: true}` (worker already finished)
   - If `current_time > start_time + timeout` -> writes `timed_out` result.json -> `{done: true}`
   - Otherwise -> `{done: false}` (keep polling)
5. Writing timed_out result.json triggers S3 event -> orchestrator re-invoked

**One watchdog per order.** If a run has 5 orders, 5 separate Step Function executions are started.

---

## 12. Gap Analysis and Known Issues

### 12.1 CRITICAL: SOPS Private Key Not Accessible to Workers

**Severity:** CRITICAL -- renders cross-account execution non-functional
**File:** `TODO/sops-key-ssm-storage.md`, `src/common/sops.py`, `src/worker/run.py`

**Problem:** `_generate_age_key()` in `sops.py` creates a temporary age keypair during the `init_job` Lambda invocation. The public key is used to encrypt the SOPS bundle. The private key file exists only in the Lambda's `/tmp` directory and is lost when the invocation ends. Workers cannot decrypt SOPS bundles because:
1. `SOPS_AGE_KEY` env var is never set
2. `SOPS_AGE_KEY_FILE` env var is never set
3. The key file does not exist in the worker's filesystem

**Documented fix plan** (from `TODO/sops-key-ssm-storage.md`):
- Store the age private key in SSM Parameter Store at `/iac-ci/sops-keys/<run_id>/<order_num>` (SecureString, 1-day TTL tag)
- init_job: after generating key, write to SSM
- Worker: read from SSM before SOPS decrypt, set `SOPS_AGE_KEY_FILE`
- Worker IAM: add `ssm:GetParameter` on `/iac-ci/sops-keys/*`
- Cleanup: SSM parameters auto-expire (no built-in TTL; need a cleanup Lambda or rely on naming convention)

**Impact:** Any order that uses SOPS encryption (which is ALL orders going through init_job) will fail at the worker's decrypt step. SSM orders (via ssm_config) do NOT use SOPS and are unaffected.

### 12.2 CRITICAL: DynamoDB order_events Table Schema Mismatch

**Severity:** CRITICAL -- will cause runtime failures in production
**File:** `infra/02-deploy/dynamodb.tf` line 17-54 vs `src/common/dynamodb.py` line 145+

**Problem:** Terraform defines the order_events table with `hash_key = "pk"`, but all Python code queries using `trace_id` as the hash key. The table will be created with `pk` as the partition key, and all `KeyConditionExpression=Key("trace_id").eq(trace_id)` queries will fail with `ValidationException` because `trace_id` is not the table's hash key.

**All unit and integration tests** create the table with `trace_id` as HASH, masking this bug.

**Fix:** Change `dynamodb.tf` line 20 from `hash_key = "pk"` to `hash_key = "trace_id"`, and update `AttributeDefinitions` accordingly. Or rename the Python code to use `pk` and store `trace_id` as the `pk` value.

### 12.3 HIGH: DynamoDB Scan Missing IAM Permission

**Severity:** HIGH -- `get_all_orders()` will fail in production
**File:** `infra/02-deploy/iam.tf` (orchestrator policy), `src/common/dynamodb.py` line 102

**Problem:** `get_all_orders()` uses `table.scan()`, but the orchestrator IAM role only grants `dynamodb:Query` (not `dynamodb:Scan`) on the orders table. This will throw `AccessDeniedException` in production.

**Fix options:**
1. Add `dynamodb:Scan` to orchestrator permissions (quick fix, but scan is expensive)
2. Add a GSI on `run_id` + `order_num` and change `get_all_orders()` to use `query()` (proper fix)

### 12.4 HIGH: No API Authentication

**Severity:** HIGH -- anyone can submit jobs
**File:** `infra/02-deploy/api_gateway.tf`

**Problem:** Both `POST /init` and `POST /ssm` API routes have no authentication. The `init_job` Lambda Function URL also has `authorization_type = "NONE"`. Any network-reachable client can submit arbitrary jobs.

**iac-ci's DESIGN.md** references `engine_webhook_secret` for HMAC validation, but the engine does not implement it. The handler's `_normalize_event()` does not check any signature.

**Fix:** Implement HMAC-SHA256 signature validation in `init_job/handler.py` and `ssm_config/handler.py`, or add IAM auth / API key auth to API Gateway.

### 12.5 MEDIUM: `get_all_orders()` Uses Full Table Scan

**Severity:** MEDIUM (performance, not correctness if Scan permission is added)
**File:** `src/common/dynamodb.py` line 96-105

**Problem:** The docstring says "Query all orders for a run_id using begins_with on pk" but the code does `table.scan(FilterExpression=Attr("run_id").eq(run_id))`. This reads every item in the table and filters client-side. With many concurrent runs, this is O(total_items) per orchestrator invocation.

**The orders table has no sort key** (HASH-only on `pk`), so `begins_with` on PK is not possible with a Query. The `pk` format is `<run_id>:<order_num>`, which would work with begins_with if the table had a sort key or if pk were used differently.

**Fix:** Add a GSI with `run_id` as HASH key, or restructure the table to use `run_id` as HASH and `order_num` as SORT.

### 12.6 MEDIUM: PR Comment Token Retrieval is a Placeholder

**Severity:** MEDIUM
**File:** `src/init_job/pr_comment.py`

**Problem:** The git token for PR comment posting is retrieved via `getattr(job, "_git_token", "")`. The `_git_token` attribute is a private attribute set on the `Job` object during the `repackage` step when the token is fetched from SSM. This is fragile:
- It relies on repackage running before pr_comment
- The attribute name starts with `_` (Python private convention)
- It's not declared in the `Job` dataclass definition
- If repackage fails or is skipped, PR comments silently fail (empty token)

### 12.7 MEDIUM: `clone_repo` Hardcodes GitHub URL

**Severity:** MEDIUM
**File:** `src/common/code_source.py`

**Problem:** `clone_repo()` constructs the clone URL as `f"https://x-access-token:{token}@github.com/{repo}"`. This hardcodes `github.com` and the token-in-URL authentication pattern. It cannot work with:
- GitHub Enterprise (different hostname)
- Bitbucket/GitLab
- SSH key authentication

The VCS abstraction in `vcs/` supports multiple providers at the comment level but the code cloning path does not.

### 12.8 MEDIUM: Finalize Does Not Update PR Comment

**Severity:** MEDIUM
**File:** `src/orchestrator/finalize.py`

**Problem:** The architecture docs (`docs/ARCHITECTURE.md`) describe "Final PR comment update (full summary)" as part of finalization. The actual `finalize.py` code writes the done endpoint and job_completed event but does NOT update any PR comment. The iac-ci layer handles this via its `RenderPR` Lambda, but the engine's own initial PR comment (posted by init_job) is never updated with final status.

### 12.9 MEDIUM: Smoke Test Missing SSM Config Lambda

**Severity:** MEDIUM
**File:** `tests/smoke/test_deploy.sh`

**Problem:** The smoke test checks for 4 Lambdas (`iac-ci-init-job`, `iac-ci-orchestrator`, `iac-ci-watchdog-check`, `iac-ci-worker`) but not `iac-ci-ssm-config`. The SSM config Lambda could fail to deploy without being detected.

### 12.10 LOW: VCS Base Class Missing `verify_webhook`

**Severity:** LOW
**File:** `src/common/vcs/base.py` vs `iac-ci/engine/CLAUDE.md`

**Problem:** The iac-ci engine docs list `verify_webhook(headers, body, secret) -> bool` as an abstract method on `VcsProvider`, but the actual implementation does not include it. Since the engine doesn't validate webhooks, this is cosmetic, but it creates a documentation discrepancy.

### 12.11 LOW: `Scan` Pagination Not Handled

**Severity:** LOW
**File:** `src/common/dynamodb.py` line 102-105

**Problem:** `get_all_orders()` calls `table.scan()` once and returns `response.get("Items", [])`. DynamoDB scan returns at most 1MB of data per call. If a run has enough orders to exceed 1MB, some orders would be silently dropped. The function needs to handle `LastEvaluatedKey` for pagination.

### 12.12 LOW: Worker Event Collection Catches All Exceptions

**Severity:** LOW
**File:** `src/worker/run.py` (`_collect_and_write_events`)

**Problem:** When a DynamoDB `put_event` fails, the exception is caught and logged but the event is counted as "not written" (count not incremented). This is a reasonable design for resilience, but means event data can be silently lost. There is no retry mechanism for individual events.

### 12.13 INFO: Naming Divergence Between Repos

**File:** Multiple

The standalone `aws-execution-engine` repo has diverged from the `iac-ci/engine/` docs in several naming conventions:

| Concept | Standalone Repo | iac-ci/engine/ Docs |
|---------|----------------|---------------------|
| Init Lambda module | `src/init_job/` | `src/process_webhook/` |
| API route for init | `POST /init` | `POST /webhook` |
| Project name in comments | `iac-ci` | `aws-exec-engine` |
| VCS base class | No `verify_webhook` | Has `verify_webhook` |
| SSM support | Full (ssm_config module) | Not mentioned |

### 12.14 INFO: Test Coverage Summary

| Category | Files | Tests | Coverage |
|----------|-------|-------|----------|
| Unit (common) | 13 | ~80+ | Good: all modules tested |
| Unit (init_job) | 6 | ~25+ | Good: all steps tested |
| Unit (orchestrator) | 5 | ~20+ | Good: all steps tested |
| Unit (watchdog) | 1 | 4 | Good |
| Unit (worker) | 2 | ~15+ | Good: commands, events, callback |
| Unit (ssm_config) | 3 | ~10+ | Good: handler, validate, models |
| Integration | 5 | ~15+ | Good: full run, failures, lock contention, events |
| Smoke | 1 | 12 checks | Good (missing ssm_config) |

All unit and integration tests use moto for AWS mocking. Tests run in Docker via `Dockerfile.test`. No real AWS resources are needed for testing.

### 12.15 INFO: Dependencies

**Production:**
- `boto3>=1.34.0`
- `requests>=2.31.0`

**Test:**
- `pytest>=7.0.0`
- `moto[all]>=5.0.0`
- `responses>=0.25.0`

**System (in Docker):**
- `sops` v3.9.4
- `age` v1.2.1 (includes `age-keygen`)
- `git`, `curl`, `jq`, `tar`, `gzip`

---

## Summary of Blocking Issues for Production Use

| # | Issue | Severity | Fix Complexity |
|---|-------|----------|----------------|
| 12.1 | SOPS private key not persisted | CRITICAL | Medium (SSM storage + worker IAM update) |
| 12.2 | order_events table schema mismatch (pk vs trace_id) | CRITICAL | Low (fix Terraform hash_key) |
| 12.3 | Missing `dynamodb:Scan` IAM permission | HIGH | Low (add to policy, or better: add GSI + use Query) |
| 12.4 | No API authentication | HIGH | Medium (implement HMAC or IAM auth) |
| 12.5 | Full table scan in get_all_orders | MEDIUM | Medium (add GSI on run_id) |

Issues 12.1 and 12.2 must be fixed before the engine can execute any job end-to-end in a real AWS environment. Issue 12.3 will also prevent production use. Issue 12.4 is a security concern that should be addressed before any network exposure.
