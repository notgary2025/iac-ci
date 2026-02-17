# CLAUDE.md — aws-exec-engine

## Project Overview

aws-exec-engine is a generic, event-driven execution system for arbitrary commands. It is AWS-native (Lambda, DynamoDB, S3, CodeBuild, Step Functions, API Gateway, ECR) and uses a single Docker image with multiple entrypoints for all Lambda functions and CodeBuild workers.

The system processes jobs containing multiple orders, queues them in DynamoDB, and executes them via Lambda or CodeBuild with full dependency resolution, cross-account credential management via SOPS, and PR comment tracking via VCS webhooks.

This engine is intentionally decoupled from IaC-specific concerns — it does not know what commands it runs. Command resolution, config parsing, and domain-specific formatting belong to a higher-level layer.

## Architecture

Two main flows:

- **Part 1 (init_job):** `process_webhook` Lambda receives job parameters, validates orders, repackages with SOPS-encrypted credentials, uploads to S3, inserts into DynamoDB, posts initial PR comment, and triggers the orchestrator via S3 event.
- **Part 2 (execute_orders):** `orchestrator` Lambda is triggered by S3 events (callbacks), acquires a per-run_id lock, evaluates dependency graphs, dispatches ready orders in parallel to Lambda or CodeBuild, and finalizes when all orders complete. Workers callback via presigned S3 PUT URLs. A Step Function watchdog per order handles timeout safety.

See `docs/ARCHITECTURE.md` for the full design.

## Repo Structure

All paths below are relative to `engine/`.

```
engine/
├── CLAUDE.md                         # this file
├── src/
│   ├── common/                       # shared libraries
│   │   ├── __init__.py
│   │   ├── models.py                 # job/order dataclasses
│   │   ├── trace.py                  # trace_id + leg generation
│   │   ├── flow.py                   # flow_id generation
│   │   ├── dynamodb.py               # orders, order_events, locks CRUD
│   │   ├── s3.py                     # upload, presign, read result.json
│   │   ├── sops.py                   # encrypt, decrypt, repackage
│   │   └── vcs/
│   │       ├── __init__.py
│   │       ├── base.py               # ABC: create/update/delete/find_by_tag
│   │       └── github.py             # GitHub: PR comments, webhook verify
│   │
│   ├── process_webhook/              # Part 1: init_job
│   │   ├── __init__.py
│   │   ├── handler.py                # Lambda entrypoint
│   │   ├── validate.py               # Step 1: validate all orders
│   │   ├── repackage.py              # Step 2: SOPS + creds + presigned URL
│   │   ├── upload.py                 # Step 3: upload exec.zip to S3
│   │   ├── insert.py                 # Step 4: insert orders to DynamoDB
│   │   └── pr_comment.py             # Step 5: init PR comment
│   │
│   ├── orchestrator/                 # Part 2: execute_orders
│   │   ├── __init__.py
│   │   ├── handler.py                # Lambda entrypoint (S3 event)
│   │   ├── lock.py                   # acquire/release run_id lock
│   │   ├── read_state.py             # Step 1: read orders + S3 results
│   │   ├── evaluate.py               # Step 2: dependency resolution
│   │   ├── dispatch.py               # Step 3: invoke Lambda/CodeBuild + watchdog
│   │   └── finalize.py               # Step 5: done endpoint + PR summary
│   │
│   ├── watchdog_check/               # timeout safety net
│   │   ├── __init__.py
│   │   └── handler.py                # check result.json or write timed_out
│   │
│   └── worker/                       # dual-purpose: Lambda + CodeBuild
│       ├── __init__.py
│       ├── handler.py                # Lambda entrypoint
│       ├── entrypoint.sh             # CodeBuild CMD (calls run.py)
│       ├── run.py                    # shared: unpack, execute, callback
│       └── callback.py               # PUT result.json to presigned URL
│
├── docs/
│   ├── ARCHITECTURE.md               # full system design
│   ├── REPO_STRUCTURE.md             # detailed file map + responsibilities
│   ├── DEPLOY.md                     # CI/CD pipeline + teardown
│   ├── VARIABLES.md                  # job_parameters_b64 reference
│   └── PROMPTS.md                    # sequential build prompts
│
├── docker/
│   └── Dockerfile                    # single image, all functions
│
├── infra/
│   ├── 00-bootstrap/                 # state bucket (local TF state)
│   ├── 01-ecr/                       # ECR repo
│   └── 02-deploy/                    # all AWS resources
│
├── scripts/
│   ├── generate_backend.sh           # generates backend.tf for a TF stage
│   └── generate_tfvars.sh            # generates terraform.tfvars
│
├── tests/
│   ├── smoke/
│   │   └── test_deploy.sh            # post-deploy verification
│   ├── unit/
│   └── integration/
│
├── .github/
│   └── workflows/
│       └── deploy.yml                # single workflow, all 6 steps
│
└── requirements.txt
```

## Key Technical Decisions

- **Single Docker image:** Based on `public.ecr.aws/lambda/python:3.14`. All Lambda functions use the same image with different `image_config.command` overrides. CodeBuild uses the default CMD (`entrypoint.sh`).
- **Cross-account execution:** No IAM role assumption at worker level. Target account credentials are fetched from SSM/Secrets Manager during repackage, encrypted into SOPS bundle, and unpacked as env vars at execution time.
- **Worker callbacks:** Presigned S3 PUT URLs baked into SOPS bundle. Workers write `result.json` with status + logs. No DynamoDB write permissions needed on worker.
- **Orchestrator is event-driven:** Triggered by S3 `ObjectCreated` events on `tmp/callbacks/runs/` prefix. No polling, no chained Lambda loops.
- **Timeout safety:** Per-order Step Function watchdog polls S3 every 60s and writes `timed_out` result.json if worker is unresponsive.
- **VCS abstraction:** ABC base class in `src/common/vcs/base.py`. GitHub implementation first, designed for Bitbucket/GitLab extension.

## DynamoDB Tables

- **orders** — PK: `<run_id>:<order_num>`, TTL: 1 day
- **order_events** — PK: `trace_id`, SK: `order_name:epoch`, GSI PK: `order_name`, GSI SK: `epoch`, TTL: 90 days. Job-level events use `_job` as order_name.
- **orchestrator_locks** — PK: `lock:<run_id>`, TTL: max_timeout

## S3 Buckets

- **Internal** (1 day lifecycle): `tmp/exec/<run_id>/<order_num>/exec.zip` and `tmp/callbacks/runs/<run_id>/<order_num>/result.json`
- **Done** (1 day lifecycle, separate bucket): `<run_id>/done`
- **State** (permanent): TF state files + teardown archive

## Tracing

- Format: `<trace_id>:<epoch_time>`
- Same `trace_id` across entire run, new epoch per leg
- `flow_id`: `<username>:<trace_id>-<flow_label>`

## Build and Deploy

Single GitHub Actions workflow with 6 steps:
1. Bootstrap state bucket (local TF state)
2. Create ECR repo (state in bucket)
3. Build + push Docker image to ECR
4. Deploy system via Terraform (state in bucket)
5. Smoke tests
6. Archive TF code + tfvars to state bucket for teardown

Inputs: `aws_region` (required), `state_bucket_name` (optional, auto-generated)

## Code Style

- Python, primary language for all Lambda functions and common libraries
- Use type hints
- Use dataclasses or Pydantic for models
- Keep functions small and testable
- No CloudWatch logging dependency — capture stdout/stderr directly via subprocess
- Use `os.system` or `subprocess.Popen` for command execution, no output buffering
- Tests use pytest with moto for AWS mocking

## Commands

```bash
# Run unit tests (from engine/)
cd tests && python -m pytest unit/ -v

# Run smoke tests (post-deploy)
bash tests/smoke/test_deploy.sh

# Build Docker image locally (from engine/)
docker build -f docker/Dockerfile -t aws-exec-engine .

# Generate terraform backend
bash scripts/generate_backend.sh <bucket_name> <stage> <region>

# Generate terraform.tfvars
bash scripts/generate_tfvars.sh <ecr_repo_url> <image_tag> <region>
```

## VCS/PR Comment Design

The engine includes a generic VCS abstraction for tracking job progress via PR comments. The design is informed by patterns in `.original/` (the archived previous system).

### Comment Tracking via Search Tags

Each job gets a unique search tag appended to the comment body. This allows the engine to find and update its own comments without relying on external state.

- **Tag format:** `iac-ci:::tag::{md5_hash}` — hash derived from repo + PR number (or caller-provided)
- **Location:** appended to the end of the comment body as `#{search_tag}`
- **Lookup:** fetch all PR comments, filter by tag substring match in body

Reference: `.original/src/iac_ci/common/orders.py` — `set_search_tag()`, `.original/src/iac_ci/common/github_pr.py` — `_filter_comment_by_tag()`

### Idempotent Upsert

Comments are managed via upsert: find existing comment by tag, then update or create.

1. `find_comment_by_tag(repo, pr_number, tag, token)` — search all comments for tag match
2. If found → `update_comment(repo, comment_id, body, token)`
3. If not found → `create_comment(repo, pr_number, body, token)`

The `.original/` system uses a delete-then-add pattern for overwrites (delete old comment, post new one so it appears at the bottom of the PR thread). The engine should support both update-in-place and delete-and-repost strategies.

Reference: `.original/src/main_pr.py` — `_upsert_comment()`, `_delete_and_add_comment()`

### Cleanup Lifecycle

Before posting final results, the engine cleans up transient comments (status updates, error messages) to avoid PR clutter.

- Multiple tag types: search tag (main), status tag, error tag, report tag
- Cleanup deletes all comments matching transient tags before posting the final summary
- Status comment ID is tracked in run metadata for direct deletion

Reference: `.original/src/iac_ci/common/orders.py` — `clean_all_pr_comments()`, `_wrapper_clean_pr_comments()`

### ABC Interface

`src/common/vcs/base.py` — abstract base class:

```python
class VcsProvider(ABC):
    @abstractmethod
    def verify_webhook(self, headers, body, secret) -> bool: ...

    @abstractmethod
    def create_comment(self, repo, pr_number, body, token) -> int: ...

    @abstractmethod
    def update_comment(self, repo, comment_id, body, token) -> bool: ...

    @abstractmethod
    def delete_comment(self, repo, comment_id, token) -> bool: ...

    @abstractmethod
    def find_comment_by_tag(self, repo, pr_number, tag, token) -> int | None: ...
```

### GitHub Implementation

`src/common/vcs/github.py` — GitHub REST API implementation:

- `verify_webhook`: HMAC-SHA256 verification of `X-Hub-Signature-256`
- `create_comment`: `POST /repos/{owner}/{repo}/issues/{pr_number}/comments`
- `update_comment`: `PATCH /repos/{owner}/{repo}/issues/comments/{comment_id}`
- `delete_comment`: `DELETE /repos/{owner}/{repo}/issues/comments/{comment_id}`
- `find_comment_by_tag`: paginated `GET` of all issue comments, filter by tag in body

### Markdown Formatting Patterns

From `.original/`, the comment body typically includes:

- Emoji status indicators (checkmark, X, warning, etc.)
- Collapsible `<details>` sections for verbose output
- Summary tables for multi-order jobs
- CI pipeline links

The engine should provide a generic comment builder that supports these patterns without coupling to IaC-specific content (e.g., no terraform plan formatting in the engine layer).
