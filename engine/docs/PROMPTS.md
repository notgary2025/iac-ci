# Build Prompts

Sequential Claude Code prompts for building aws-exec-engine step by step. Run each prompt in a fresh context with `engine/CLAUDE.md` loaded. Complete and test each step before moving to the next. All paths below are relative to `engine/`.

```mermaid
flowchart LR
    P1["Phase 1<br><b>Common Libraries</b><br><i>models, trace, flow<br>dynamodb, s3, sops, vcs</i>"]
    P2["Phase 2<br><b>Lambda Functions</b><br><i>process_webhook<br>orchestrator, worker<br>watchdog_check</i>"]
    P3["Phase 3<br><b>Docker</b><br><i>Dockerfile<br>requirements.txt</i>"]
    P4["Phase 4<br><b>Terraform</b><br><i>00-bootstrap<br>01-ecr, 02-deploy</i>"]
    P5["Phase 5<br><b>CI/CD</b><br><i>scripts, workflow<br>smoke tests</i>"]
    P6["Phase 6<br><b>Integration</b><br><i>E2E tests</i>"]

    P1 --> P2 --> P3 --> P4 --> P5 --> P6

    style P1 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style P2 fill:#3d1f00,stroke:#f97316,color:#e2e8f0
    style P3 fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style P4 fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style P5 fill:#3d2b00,stroke:#eab308,color:#e2e8f0
    style P6 fill:#003d2b,stroke:#10b981,color:#e2e8f0
```

---

## Phase 1: Common Libraries

### P1.1 — models.py

```
Read CLAUDE.md and docs/ARCHITECTURE.md, then docs/VARIABLES.md.

Create src/common/models.py with dataclasses for:

- Order: all per-order fields from VARIABLES.md (cmds, timeout, order_name, git_repo, git_folder, s3_location, env_vars, ssm_paths, secret_manager_paths, sops_key, use_lambda, queue_id, dependencies, must_succeed, callback_url)
- Job: all global fields (git_repo, pr_number or issue_number, git_token_location, git_ssh_key_location, username, flow_label, pr_comment_search_tag, presign_expiry, job_timeout) plus a list of Orders
- OrderEvent: trace_id, order_name, epoch, event_type, status, log_location, execution_url, message, flow_id, run_id
- LockRecord: run_id, orchestrator_id, status, acquired_at, ttl, flow_id, trace_id
- DynamoDB record representations for orders table (PK: run_id:order_num)

Use Python dataclasses with type hints. Include from_b64 and to_b64 class methods on Job for decoding/encoding job_parameters_b64. Include from_dict and to_dict methods on all classes. Include status constants: QUEUED, RUNNING, SUCCEEDED, FAILED, TIMED_OUT. Include reserved order name constant: _job for job-level events.
```

### P1.2 — trace.py

```
Read CLAUDE.md and docs/ARCHITECTURE.md (Tracing section).

Create src/common/trace.py:

- generate_trace_id(): returns random hex string (8 chars)
- create_leg(trace_id): returns "<trace_id>:<current_epoch_time>"
- parse_leg(leg_str): returns (trace_id, epoch_time) tuple

Keep it simple. Use time.time() for epoch. Use secrets.token_hex(4) for trace_id generation.
```

### P1.3 — flow.py

```
Read CLAUDE.md and docs/ARCHITECTURE.md (Tracing section).

Create src/common/flow.py:

- generate_flow_id(username, trace_id, flow_label="exec"): returns "<username>:<trace_id>-<flow_label>"
- parse_flow_id(flow_id): returns (username, trace_id, flow_label) tuple

Simple string formatting. No external dependencies.
```

### P1.4 — dynamodb.py

```
Read CLAUDE.md and docs/ARCHITECTURE.md (DynamoDB Tables section).

Create src/common/dynamodb.py using boto3:

Orders table operations:
- put_order(run_id, order_num, order_data): insert order record
- get_order(run_id, order_num): get single order
- get_all_orders(run_id): query all orders for a run_id
- update_order_status(run_id, order_num, status, extra_fields=None): update status + last_update

Order events table operations:
- put_event(trace_id, order_name, event_type, status, extra_fields=None): insert event with current epoch as SK
- get_events(trace_id, order_name_prefix=None): query events, optional begins_with filter
- get_latest_event(trace_id, order_name): get most recent event for an order

Orchestrator locks table operations:
- acquire_lock(run_id, orchestrator_id, ttl, flow_id, trace_id): conditional put (attribute_not_exists OR status=completed)
- release_lock(run_id): update status to completed
- get_lock(run_id): get current lock record

Use environment variables for table names: IAC_CI_ORDERS_TABLE, IAC_CI_ORDER_EVENTS_TABLE, IAC_CI_LOCKS_TABLE. All functions should accept an optional dynamodb_resource parameter for testing.
```

### P1.5 — s3.py

```
Read CLAUDE.md and docs/ARCHITECTURE.md (S3 Layout section).

Create src/common/s3.py using boto3:

- upload_exec_zip(bucket, run_id, order_num, file_path): upload to tmp/exec/<run_id>/<order_num>/exec.zip
- generate_callback_presigned_url(bucket, run_id, order_num, expiry=7200): presigned PUT URL for tmp/callbacks/runs/<run_id>/<order_num>/result.json
- read_result(bucket, run_id, order_num): read and parse result.json, return None if not exists
- write_result(callback_url, status, log): PUT result.json to presigned URL using requests library
- write_init_trigger(bucket, run_id): write tmp/callbacks/runs/<run_id>/0000/result.json
- write_done_endpoint(bucket, run_id, summary): write <run_id>/done to done bucket
- check_result_exists(bucket, run_id, order_num): return True/False if result.json exists

Use environment variables for bucket names: IAC_CI_INTERNAL_BUCKET, IAC_CI_DONE_BUCKET.
```

### P1.6 — sops.py

```
Read CLAUDE.md and docs/ARCHITECTURE.md (Cross-Account Execution Model section).

Create src/common/sops.py:

- encrypt_env(env_vars, sops_key=None): encrypt dict of env vars with SOPS. If no sops_key provided, generate a temporary age key. Write encrypted file. Return path to encrypted file and the key used.
- decrypt_env(encrypted_path, sops_key): decrypt SOPS file, return dict of env vars
- repackage_order(code_dir, env_vars, ssm_values, secret_values, callback_url, sops_key=None): 
  - merge env_vars + ssm_values + secret_values + {"CALLBACK_URL": callback_url}
  - encrypt with SOPS
  - write env_vars.env (plaintext var names only, no values)
  - write secrets.src (list of SSM/secrets manager paths fetched)
  - return path to repackaged directory

SOPS operations use subprocess to call the sops binary. Use age for key generation when auto-generating (subprocess call to age-keygen).
```

### P1.7 — vcs/base.py + github.py

```
Read CLAUDE.md and docs/ARCHITECTURE.md.

Create src/common/vcs/base.py:

ABC class VcsProvider with abstract methods:
- verify_webhook(headers, body, secret): return bool
- create_comment(repo, pr_number, body, token): return comment_id
- update_comment(repo, comment_id, body, token): return bool
- find_comment_by_tag(repo, pr_number, tag, token): return comment_id or None
- delete_comment(repo, comment_id, token): return bool

Create src/common/vcs/github.py:

GitHubProvider(VcsProvider) implementation:
- verify_webhook: HMAC-SHA256 verification of X-Hub-Signature-256
- create_comment: POST to GitHub REST API /repos/{repo}/issues/{pr_number}/comments
- update_comment: PATCH to /repos/{repo}/issues/comments/{comment_id}
- find_comment_by_tag: GET all comments, search for tag string in body
- delete_comment: DELETE /repos/{repo}/issues/comments/{comment_id}

Use requests library for HTTP calls. Token passed as Authorization: Bearer header. Handle pagination for find_comment_by_tag.
```

### P1.8 — Unit Tests for Common

```
Read CLAUDE.md and all files in src/common/.

Create unit tests in tests/unit/ for all common modules:

- test_models.py: test dataclass creation, from_b64/to_b64 round-trip, from_dict/to_dict, status constants
- test_trace.py: test generate_trace_id format, create_leg format, parse_leg round-trip
- test_flow.py: test generate_flow_id format, parse_flow_id round-trip, default flow_label
- test_dynamodb.py: use moto to mock DynamoDB. Test all CRUD operations, conditional lock acquire/release, TTL fields
- test_s3.py: use moto to mock S3. Test upload, presigned URL generation, read/write result.json, init trigger, done endpoint
- test_sops.py: mock subprocess calls to sops/age-keygen. Test encrypt/decrypt round-trip, repackage_order file layout
- test_vcs_github.py: use responses library to mock GitHub API. Test webhook verification, CRUD on comments, find_comment_by_tag with pagination

Use pytest. Each test file should be independent. Use fixtures for common setup.
```

---

## Phase 2: Lambda Functions

### P2.1 — process_webhook

```
Read CLAUDE.md, docs/ARCHITECTURE.md (Part 1 section), docs/VARIABLES.md, and all files in src/common/.

Create src/process_webhook/:

handler.py:
- Lambda entrypoint that accepts API Gateway, SNS, direct invoke, and Lambda URL events
- Normalize event format regardless of trigger source
- Extract job_parameters_b64 from event body
- Call process_job_and_insert_orders()
- Return HTTP response with run_id, trace_id, flow_id, done_endpt, pr_search_tag

validate.py:
- validate_orders(job): iterate all orders, check cmds non-empty, timeout present, has code source (s3_location or git_repo+git_token_location). Return list of errors or empty list.
- Fail fast on first invalid order.

repackage.py:
- repackage_orders(job, run_id, trace_id): for each order, fetch code (git clone or S3 download), fetch SSM/secrets manager values, generate presigned callback URL, call sops.repackage_order(), re-zip. Return list of repackaged order paths + callback URLs.

upload.py:
- upload_orders(repackaged_orders, run_id, bucket): upload each exec.zip to S3. Optional stripped copy.

insert.py:
- insert_orders(job, run_id, flow_id, trace_id, repackaged_orders): insert each order into DynamoDB orders table with all fields. Write initial job-level order_event (_job:started).

pr_comment.py:
- init_pr_comment(job, run_id, flow_id, search_tag): use VcsPrHelper to post initial PR comment with order summary table.

The handler orchestrates: generate trace_id/run_id/flow_id → validate → repackage → upload → insert → pr_comment → write init trigger to S3 → return response.
```

### P2.2 — Unit Tests for process_webhook

```
Read CLAUDE.md and all files in src/process_webhook/ and src/common/.

Create unit tests in tests/unit/ for process_webhook:

- test_validate.py: test valid orders pass, missing cmds fails, missing timeout fails, missing code source fails, fail-fast behavior
- test_repackage.py: mock git clone, S3 download, SSM/secrets fetch, SOPS encrypt. Test repackage produces correct file structure.
- test_upload.py: use moto S3. Test exec.zip uploaded to correct path. Test stripped copy if requested.
- test_insert.py: use moto DynamoDB. Test all orders inserted with correct fields. Test job-level _job event written. Test TTL set.
- test_pr_comment.py: mock VCS provider. Test comment body includes search_tag, run_id, flow_id, order summary.
- test_handler.py: mock all downstream calls. Test API Gateway event parsing, SNS event parsing, direct invoke parsing. Test full flow returns correct response.

Use pytest + moto + responses.
```

### P2.3 — orchestrator

```
Read CLAUDE.md, docs/ARCHITECTURE.md (Part 2 section), and all files in src/common/.

Create src/orchestrator/:

handler.py:
- Lambda entrypoint triggered by S3 event
- Parse run_id from S3 key path: tmp/callbacks/runs/<run_id>/<order_num>/result.json
- Call execute_orders(run_id)

lock.py:
- acquire_lock(run_id, flow_id, trace_id): wrapper around dynamodb.acquire_lock. Returns True/False.
- release_lock(run_id): wrapper around dynamodb.release_lock.
- If lock not acquired, handler exits immediately.

read_state.py:
- read_state(run_id): query all orders from DynamoDB. For each order with status=running, check S3 for result.json. If found, parse result, update order status in DynamoDB, write order_event, update PR comment. Return current state of all orders.

evaluate.py:
- evaluate_orders(orders): for each queued order, check dependencies. Return three lists: ready_to_dispatch, failed_due_to_deps, still_waiting. An order with a failed dependency where must_succeed=true goes into failed_due_to_deps.

dispatch.py:
- dispatch_orders(ready_orders, run_id, flow_id, trace_id): for each ready order, invoke Lambda or start CodeBuild based on use_lambda flag. Start watchdog Step Function. Update order status to running. Write order_event. Update PR comment. All dispatched in parallel using concurrent.futures.

finalize.py:
- check_and_finalize(orders, run_id, flow_id, trace_id, job): check if all orders are terminal (succeeded/failed/timed_out). If yes: determine job status (all succeeded=succeeded, any must_succeed failed=failed, timeout=timed_out), write job-level order_event, write done endpoint, final PR comment, release lock. If no: release lock and exit (next S3 callback will re-trigger).

The handler orchestrates: parse run_id → acquire lock (exit if not acquired) → read state → evaluate → dispatch ready → check and finalize or release lock.
```

### P2.4 — Unit Tests for orchestrator

```
Read CLAUDE.md and all files in src/orchestrator/ and src/common/.

Create unit tests in tests/unit/ for orchestrator:

- test_orchestrator_lock.py: use moto DynamoDB. Test acquire succeeds first time, fails when lock exists, succeeds when lock is completed.
- test_read_state.py: use moto DynamoDB + S3. Test reads orders correctly. Test detects new result.json files. Test updates order status and writes events.
- test_evaluate.py: test no-dep orders are ready. Test all-deps-succeeded makes order ready. Test failed dep with must_succeed fails the order. Test running deps means wait.
- test_dispatch.py: mock Lambda invoke + CodeBuild start + Step Function start. Test Lambda dispatch path. Test CodeBuild dispatch path. Test watchdog started. Test parallel dispatch.
- test_finalize.py: use moto S3 + DynamoDB. Test all succeeded = job succeeded. Test must_succeed failure = job failed. Test done endpoint written. Test lock released. Test not-all-done releases lock without finalizing.
- test_handler.py: mock all downstream. Test S3 event parsing extracts run_id. Test lock not acquired = exit. Test full flow.

Use pytest + moto + responses.
```

### P2.5 — watchdog_check

```
Read CLAUDE.md and docs/ARCHITECTURE.md (Watchdog section).

Create src/watchdog_check/handler.py:

Lambda handler invoked by Step Function. Receives input:
  - run_id
  - order_num
  - timeout (seconds)
  - start_time (epoch when order was dispatched)
  - internal_bucket

Logic:
1. Check if result.json exists at tmp/callbacks/runs/<run_id>/<order_num>/result.json
2. If exists: return {"done": true}
3. If not exists: check if current_time > start_time + timeout
   - If timeout exceeded: write result.json with {"status": "timed_out", "log": "Worker unresponsive, timed out by watchdog"}, return {"done": true}
   - If not exceeded: return {"done": false}

Step Function uses the return value to decide whether to loop (Wait 60s) or exit.
```

### P2.6 — Unit Tests for watchdog_check

```
Read CLAUDE.md and src/watchdog_check/handler.py.

Create tests/unit/test_watchdog.py:

- test_result_exists_returns_done: mock S3 with result.json present → done=true
- test_no_result_not_timed_out: mock S3 empty, current_time < start_time + timeout → done=false
- test_no_result_timed_out: mock S3 empty, current_time > start_time + timeout → writes timed_out result.json, done=true
- test_timed_out_result_content: verify written result.json has correct status and log message

Use pytest + moto.
```

### P2.7 — worker

```
Read CLAUDE.md and docs/ARCHITECTURE.md (Worker section).

Create src/worker/:

handler.py:
- Lambda entrypoint. Receives event with s3_location (path to exec.zip) and internal_bucket.
- Calls run(s3_location, internal_bucket).

entrypoint.sh:
- #!/bin/bash
- Reads S3_LOCATION and INTERNAL_BUCKET from environment
- Calls: python -m src.worker.run

run.py:
- run(s3_location, internal_bucket):
  1. Download exec.zip from S3 to /tmp
  2. Extract zip
  3. Find and decrypt SOPS file → env vars loaded into os.environ
  4. Read cmds from order config
  5. For each cmd: execute with subprocess.Popen, capture stdout+stderr in real-time (no buffering), track exit code
  6. Determine status: exit code 0 = succeeded, non-zero = failed
  7. Call callback with status + combined logs
  8. Return status

callback.py:
- send_callback(callback_url, status, log):
  - PUT to presigned URL with JSON body: {"status": status, "log": log}
  - Use requests library
  - Retry up to 3 times on failure
  - If all retries fail, log error (orchestrator watchdog will handle timeout)

Worker should handle its own timeout: read TIMEOUT from env vars, wrap cmd execution in a timeout. If timeout exceeded, set status to timed_out and callback.
```

### P2.8 — Unit Tests for worker

```
Read CLAUDE.md and all files in src/worker/.

Create unit tests in tests/unit/:

- test_worker_run.py: mock S3 download, mock SOPS decrypt, mock subprocess.Popen. Test successful cmd execution → succeeded. Test failed cmd → failed. Test timeout → timed_out. Test multiple cmds execute in order. Test stdout/stderr captured.
- test_worker_callback.py: mock requests.put. Test successful PUT. Test retry on failure. Test all retries exhausted logs error. Test correct JSON payload.

Use pytest + moto + responses.
```

---

## Phase 3: Docker

### P3.1 — Dockerfile + requirements.txt

```
Read CLAUDE.md and docs/REPO_STRUCTURE.md (Docker Image Strategy section).

Create docker/Dockerfile:
- Base: public.ecr.aws/lambda/python:3.14
- Install system deps: jq, curl, git
- Install sops binary (download from GitHub releases)
- Install age binary (for SOPS key generation)
- Copy requirements.txt and pip install to LAMBDA_TASK_ROOT
- Copy src/ to LAMBDA_TASK_ROOT
- Default CMD: src.worker.handler.handler

Create requirements.txt:
- boto3
- requests
- pyyaml (if needed for SOPS)

Verify the image builds successfully:
  docker build -f docker/Dockerfile -t iac-ci .

Verify each entrypoint works:
  docker run iac-ci src.process_webhook.handler.handler (expect clean import error, not crash)
  docker run iac-ci src.orchestrator.handler.handler
  docker run iac-ci src.watchdog_check.handler.handler
  docker run iac-ci src.worker.handler.handler
```

---

## Phase 4: Terraform

### P4.1 — infra/00-bootstrap

```
Read CLAUDE.md and docs/DEPLOY.md (Step 1 section).

Create infra/00-bootstrap/:

main.tf:
- S3 bucket with:
  - versioning enabled
  - server-side encryption (AES256)
  - block all public access
  - force_destroy = false (safety)

variables.tf:
- state_bucket_name (string, required)
- aws_region (string, required)

outputs.tf:
- bucket_name
- bucket_arn

This uses LOCAL state only. No backend.tf.

Validate: terraform init && terraform validate
```

### P4.2 — infra/01-ecr

```
Read CLAUDE.md and docs/DEPLOY.md (Step 2 section).

Create infra/01-ecr/:

main.tf:
- ECR repository "iac-ci"
- Image scanning on push enabled
- Lifecycle policy: keep last 10 images
- Image tag mutability: MUTABLE (for :latest tag)

variables.tf:
- aws_region (string)

outputs.tf:
- ecr_repo_url
- ecr_repo_arn

Note: backend.tf is generated at deploy time by scripts/generate_backend.sh. Do not create a backend.tf in the repo.

Validate: terraform init && terraform validate (with local backend for validation only)
```

### P4.3 — infra/02-deploy

```
Read CLAUDE.md, docs/DEPLOY.md (Step 4), docs/ARCHITECTURE.md (full document for resource details).

Create infra/02-deploy/:

variables.tf:
- image_tag (string)
- ecr_repo (string)
- aws_region (string)

api_gateway.tf:
- HTTP API
- POST /webhook route → process_webhook Lambda integration
- Stage: $default with auto_deploy

lambdas.tf:
- 4 Lambda functions, all package_type=Image, same image_uri, different image_config.command:
  - process_webhook: cmd=src.process_webhook.handler.handler, timeout=300, memory=512
  - orchestrator: cmd=src.orchestrator.handler.handler, timeout=600, memory=512
  - watchdog_check: cmd=src.watchdog_check.handler.handler, timeout=60, memory=256
  - worker: cmd=src.worker.handler.handler, timeout=600, memory=1024
- Environment variables on each Lambda for table names and bucket names

step_functions.tf:
- Watchdog state machine definition:
  - Invoke watchdog_check Lambda
  - Choice: if done=true → Succeed, else → Wait 60s → loop back

dynamodb.tf:
- orders table: PK=pk (string), TTL on ttl field, on-demand billing
- order_events table: PK=pk (string), SK=sk (string), TTL on ttl field, on-demand billing
  - GSI: order_name_index, PK=order_name (string), SK=epoch (number)
- orchestrator_locks table: PK=pk (string), TTL on ttl field, on-demand billing

s3.tf:
- Internal bucket: lifecycle rule delete after 1 day, block public access, encryption
- Done bucket: lifecycle rule delete after 1 day, encryption
- S3 event notification on internal bucket: prefix=tmp/callbacks/runs/, suffix=result.json → orchestrator Lambda

codebuild.tf:
- CodeBuild project using ECR image, default CMD
- Compute type: BUILD_GENERAL1_SMALL

iam.tf:
- process_webhook role: DynamoDB (orders, order_events), S3 (internal), SSM, Secrets Manager, Lambda invoke (for potential direct invoke use case)
- orchestrator role: DynamoDB (all 3 tables), S3 (internal, done), Lambda invoke (worker), CodeBuild start, Step Functions start
- watchdog_check role: S3 read/write (internal bucket callbacks prefix only)
- worker role: S3 read (internal bucket exec prefix only)
- codebuild role: ECR pull, S3 read (internal bucket exec prefix only)

s3_notifications.tf:
- Lambda permission for S3 to invoke orchestrator
- S3 bucket notification configuration

outputs.tf:
- api_gateway_url
- lambda function names
- table names
- bucket names

Validate: terraform init && terraform validate
```

### P4.4 — Terraform Validation

```
Read CLAUDE.md and all files in infra/.

For each terraform stage (00-bootstrap, 01-ecr, 02-deploy):
- Run terraform init with local backend
- Run terraform validate
- Run terraform fmt -check
- Fix any issues

For 02-deploy specifically, verify:
- All Lambda functions reference the same ECR image
- All IAM policies follow least privilege
- All DynamoDB tables have TTL enabled
- S3 lifecycle rules are set
- S3 event notification targets orchestrator Lambda
- Step Function definition is valid JSON
```

---

## Phase 5: CI/CD

### P5.1 — Scripts

```
Read CLAUDE.md and docs/DEPLOY.md.

Create scripts/generate_backend.sh:
- Arguments: bucket_name, stage_key, region
- Generates backend.tf with:
  terraform {
    backend "s3" {
      bucket = "<bucket_name>"
      key    = "<stage_key>/terraform.tfstate"
      region = "<region>"
    }
  }
- Writes to current directory

Create scripts/generate_tfvars.sh:
- Arguments: ecr_repo_url, image_tag, region
- Generates terraform.tfvars with all required variables
- Writes to current directory

Both scripts should be idempotent (overwrite existing files).
Make both executable: chmod +x.
```

### P5.2 — GitHub Actions Workflow

```
Read CLAUDE.md, docs/DEPLOY.md (full document).

Create .github/workflows/deploy.yml:

Trigger: workflow_dispatch with inputs:
  - aws_region (required)
  - state_bucket_name (optional, default empty)

Jobs (single job, sequential steps):

1. Bootstrap:
   - Generate bucket name if not provided (random 5 chars)
   - cd infra/00-bootstrap
   - terraform init
   - terraform apply -auto-approve -var state_bucket_name=X -var aws_region=X

2. ECR:
   - cd infra/01-ecr
   - generate backend.tf pointing to state bucket
   - terraform init
   - terraform apply -auto-approve

3. Build + Push:
   - Login to ECR
   - docker build -f docker/Dockerfile -t <ecr_repo>:$GITHUB_SHA -t <ecr_repo>:latest .
   - docker push both tags

4. Deploy:
   - cd infra/02-deploy
   - generate backend.tf
   - generate terraform.tfvars
   - terraform init
   - terraform apply -auto-approve

5. Smoke Tests:
   - Run tests/smoke/test_deploy.sh
   - Pass API gateway URL and resource names as env vars

6. Archive:
   - Zip infra/01-ecr + infra/02-deploy with generated backend.tf and terraform.tfvars
   - Include TEARDOWN.md
   - Upload to s3://<state_bucket>/archive/iac-ci-teardown-$GITHUB_SHA.zip

Use OIDC or access keys for AWS auth. Cache terraform providers.
```

### P5.3 — Smoke Tests

```
Read CLAUDE.md and docs/DEPLOY.md (Step 5 section).

Create tests/smoke/test_deploy.sh:

Accepts environment variables:
- API_GATEWAY_URL
- AWS_REGION
- ORDERS_TABLE
- ORDER_EVENTS_TABLE
- LOCKS_TABLE
- INTERNAL_BUCKET
- DONE_BUCKET

Tests:
1. API Gateway responds (curl POST, expect 400 with no payload)
2. Each Lambda function exists (aws lambda get-function)
3. Each DynamoDB table exists and has correct key schema (aws dynamodb describe-table)
4. Each S3 bucket exists (aws s3api head-bucket)
5. ECR image exists (aws ecr describe-images)
6. Step Function exists (aws stepfunctions describe-state-machine)
7. S3 notification configured on internal bucket (aws s3api get-bucket-notification-configuration)

Exit 0 if all pass, exit 1 on any failure. Print clear pass/fail for each test.
```

---

## Phase 6: Integration

### P6.1 — End-to-End Test

```
Read CLAUDE.md and all docs.

Create tests/integration/test_init_job.py:

Test the full init_job flow against real (or localstack) AWS:
- Create a minimal job_parameters_b64 with 2 orders (no deps)
- Invoke process_webhook Lambda
- Verify: run_id returned, orders in DynamoDB, exec.zip in S3, init trigger written

Create tests/integration/test_orchestrator.py:

Test orchestrator flow:
- Pre-populate DynamoDB with orders
- Write a result.json to S3 (simulating worker callback)
- Verify: orchestrator picks it up, updates order status, evaluates deps, dispatches next wave

Create tests/integration/test_full_run.py:

End-to-end:
- Submit job with 3 orders: order-1 (no deps), order-2 (no deps), order-3 (depends on 1+2)
- Mock worker to auto-write result.json after short delay
- Verify: all orders execute in correct wave order, done endpoint written, PR comment updated at each stage

These tests require AWS credentials or localstack. Mark with @pytest.mark.integration.
```
