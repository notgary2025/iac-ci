# iac-ci Comprehensive Codebase Analysis

Generated: 2026-02-18

---

## 1. Component-by-Component Status

### 1.1 webhook module (`/home/gary/project/repos/temp/iac-ci/src/webhook/`)

**Status: FULLY IMPLEMENTED**

| File | Purpose | State |
|---|---|---|
| `handler.py` | Lambda entrypoint (`iac-ci-trigger-stepf`) | Complete |
| `parse_event.py` | Event source detection + GitHub payload parsing | Complete |
| `validate.py` | HMAC-SHA256 signature verification | Complete |

**handler.py** receives events from API Gateway, SNS, or direct invocation. It calls `detect_event_source()` to classify the source, extracts the raw body, verifies the HMAC signature via `verify_webhook_signature()`, and starts the Step Function execution via `sfn_client.start_execution()`.

**parse_event.py** implements `detect_event_source(event)` which returns `"api_gateway"`, `"sns"`, or `"direct"`. The `parse_github_event(body, event_type)` function handles `issue_comment`, `pull_request`, and `issues` event types, normalizing them into a `WebhookInfo` dataclass.

**validate.py** implements `verify_webhook_signature(secret, payload, signature)` -- a 6-line HMAC-SHA256 comparison.

**Tests:** `/home/gary/project/repos/temp/iac-ci/tests/unit/test_webhook.py` -- 40+ tests across 8 test classes (TestVerifySignature, TestDetectEventSource, TestExtractNormalizedEvent, TestParseGitHubEvent, TestHandlerAPIGateway, TestHandlerSNS, TestHandlerDirect, TestHandlerSFNPayload). Coverage appears comprehensive.

**TODOs/Gaps:** None identified. Module is fully implemented and tested.

---

### 1.2 command module (`/home/gary/project/repos/temp/iac-ci/src/command/`)

**Status: FULLY IMPLEMENTED**

| File | Purpose | State |
|---|---|---|
| `handler.py` | Lambda entrypoint (`iac-ci-parse-command`) | Complete |
| `grammar.py` | Command grammar parser | Complete |
| `validator.py` | Command validation against configs | Complete |

**handler.py** extracts `comment_body` from the webhook info, calls `parse_command()`, and calls `validate_command()`. Blocks mutating actions (apply, destroy, pipeline) from issues (not PRs). Returns the parsed `Command` dict merged into the event. Falls through to `{"action": "noop"}` for non-matching comments. Auto-detects `plan` from `pull_request` events without comment.

**grammar.py** implements `parse_command(text)` returning a `Command` dataclass. Supported grammar:
- `plan iac-ci <folder1,folder2>` / `plan iac-ci -all`
- `apply iac-ci <folder1,folder2>` / `destroy iac-ci <folder1,folder2>`
- `report iac-ci <folder>` (alias: `drift`)
- `costs iac-ci <report_name>`
- `exec pipeline iac-ci <pipeline_name>`
- `confirm <action> <confirmation_id>`

The `_parse_folder_list(text)` helper splits comma-separated folder names.

**validator.py** implements `validate_command(cmd, global_config, folder_configs)`. Validates:
- Folder existence in config for plan/apply/destroy/drift/report
- Pipeline existence for pipeline commands
- Cost report existence for costs commands
- Folder-level apply/destroy permission (from `FolderConfig.apply` / `FolderConfig.destroy`)

**Tests:**
- `test_command_handler.py` -- plan, confirm, pipeline, costs, noop, auto-plan, issue blocking
- `test_grammar.py` -- plan/apply/destroy/report/drift/pipeline/confirm edge cases
- `test_validator.py` -- plan/apply/destroy/report/drift/pipeline/costs/confirm validation

**TODOs/Gaps:** None identified. Module is fully implemented and tested.

---

### 1.3 package module (`/home/gary/project/repos/temp/iac-ci/src/package/`)

**Status: FULLY IMPLEMENTED**

| File | Purpose | State |
|---|---|---|
| `handler.py` | Lambda entrypoint (`iac-ci-validate-and-build`) | Complete |
| `job_builder.py` | Builds `JobPayload` with chained dependencies | Complete |
| `cmd_resolver.py` | Translates action + FolderConfig into shell commands | Complete |
| `cost_query.py` | Builds AWS Cost Explorer queries | Complete |
| `git_clone.py` | Shallow clone, commit checkout, file reading | Complete |

**handler.py** is the most complex Lambda. It:
1. Shallow-clones the repo via `git_clone.clone_repo()`
2. Reads `.iac_ci/config.yaml` from repo root (global config) and per-folder
3. Re-validates the command against the checked-out configs
4. Calls `build_job_payload()`, `build_pipeline_payload()`, or `build_cost_payload()` based on action
5. Discovers all folders via `_discover_all_folders()` when `-all` flag is set
6. Returns `{"job_payload": payload.to_dict(), ...}` merged into event

**cmd_resolver.py** maps actions to concrete commands via `RESOLVERS` dict:
- `plan` -> `[init, validate, fmt -check, plan -out=plan.out, tfsec, infracost]`
- `apply` -> `[init, apply -auto-approve]` (sets `use_lambda=False` for CodeBuild)
- `destroy` -> `[init, destroy -auto-approve]` (sets `use_lambda=False` for CodeBuild)
- `drift` -> `[init, plan -detailed-exitcode]`
- `report` -> same as `drift`

Uses `FolderConfig.binary` and `FolderConfig.runtime_version` properties to resolve the correct binary (`tofu`/`terraform`).

**job_builder.py** implements:
- `build_job_payload(cmd, folders, folder_configs, settings, webhook_info)` -- creates `JobPayload` with chained `dependencies` (order N depends on order N-1)
- `build_pipeline_payload(...)` -- resolves pipeline folders from `global_config.pipelines`, always uses `action="plan"`
- `build_cost_payload(...)` -- creates orders with cost query commands

**Tests:**
- `test_job_builder.py` -- single/multi folder, chained deps, apply uses CodeBuild, to_dict roundtrip, pipeline, cost report
- `test_cmd_resolver.py` -- all action types verified

**TODOs/Gaps:**
- **IMPORTANT**: `cmd_resolver.py` uses `use_lambda=True` for plan and `use_lambda=False` for apply/destroy. The engine now expects `execution_target` field (see Gap Analysis section 7).

---

### 1.4 submit module (`/home/gary/project/repos/temp/iac-ci/src/submit/`)

**Status: IMPLEMENTED (with integration gaps)**

| File | Purpose | State |
|---|---|---|
| `handler.py` | Lambda entrypoint (`iac-ci-submit-to-engine`) | Complete but has integration issues |

**handler.py** performs:
1. Reads `engine_api_url` and `engine_webhook_secret` from `event["settings"]`
2. JSON-encodes `job_payload` with compact separators, then base64-encodes
3. Computes HMAC-SHA256 signature (`X-Hub-Signature-256` header)
4. POSTs to `engine_api_url` with `{"job_parameters_b64": payload_b64}`
5. Returns `run_id`, `trace_id`, `done_bucket`, `done_key` from engine response

**Critical code (line 41-49):**
```python
resp = requests.post(
    engine_api_url,
    json={"job_parameters_b64": payload_b64},
    headers={
        "X-Hub-Signature-256": signature,
        "Content-Type": "application/json",
    },
    timeout=30,
)
```

**Tests:** No dedicated test file for submit module found in `tests/unit/`.

**TODOs/Gaps:**
1. **No URL path appended**: Posts to `engine_api_url` directly. The engine expects `POST /init`. If `engine_api_url` is stored as `https://xxx.execute-api.region.amazonaws.com` (without `/init`), this will fail. The engine's API Gateway has `POST /init` and `POST /ssm` as the two routes.
2. **No error retry logic**: Single POST with 30s timeout, no retries.
3. **No test coverage**: Missing unit tests.

---

### 1.5 poll module (`/home/gary/project/repos/temp/iac-ci/src/poll/`)

**Status: FULLY IMPLEMENTED**

| File | Purpose | State |
|---|---|---|
| `handler.py` | Lambda entrypoint (`iac-ci-poll-done`) | Complete |

**handler.py** checks `done_bucket` + `done_key` via `s3.head_object()` to determine if the engine job is complete. Tracks `submit_time` for timeout detection. Returns `{"done": True/False, "timed_out": True/False}` merged into event. If the done file exists, reads it via `get_json()` and merges `done_result` into event.

**Tests:** No dedicated test file for poll module found in `tests/unit/`.

**TODOs/Gaps:**
1. **No test coverage**: Missing unit tests.
2. The `poll_interval` comes from `event["poll_interval"]` (set by Step Function `WaitBeforePoll` state), which should originate from `GlobalSettings.poll_interval`. This propagation path is complete.

---

### 1.6 render module (`/home/gary/project/repos/temp/iac-ci/src/render/`)

**Status: FULLY IMPLEMENTED**

| File | Purpose | State |
|---|---|---|
| `handler.py` | Lambda entrypoint (`iac-ci-render-pr`) | Complete |
| `event_reader.py` | Reads order_events from engine DynamoDB | Complete |
| `timeout_handler.py` | Lambda entrypoint (`iac-ci-render-timeout`) | Complete |
| `formatters/base.py` | ABC BaseFormatter | Complete |
| `formatters/summary.py` | Multi-folder summary table | Complete |
| `formatters/tf_plan.py` | Terraform plan diff | Complete |
| `formatters/tf_validate.py` | Validation errors | Complete |
| `formatters/tf_fmt.py` | Format check results | Complete |
| `formatters/tfsec.py` | Security scan with severity table | Complete |
| `formatters/infracost.py` | Cost estimate with breakdown | Complete |
| `formatters/cost_report.py` | AWS Cost Explorer results | Complete |
| `formatters/drift.py` | Drift detection with plan diff | Complete |

**handler.py** reads order_events from the engine's DynamoDB table via `read_events(trace_id)`, groups by order_name, runs each order's events through the formatter registry, assembles the final PR comment, and uses `delete_and_repost()` to update the PR. Cleans up transient status comments.

**event_reader.py** queries the engine's `order_events` DynamoDB table by `trace_id` (PK), groups results by `order_name` (extracted from SK format `order_name:epoch`).

**Formatters** all inherit from `BaseFormatter` (ABC) with `format(events: list[dict]) -> str` method. Each formatter emits collapsible `<details>` sections with appropriate status icons.

**Tests:** `test_formatters.py` covers all 8 formatters.

**TODOs/Gaps:**
1. **Hardcoded table name**: `event_reader.py` line 10 defaults `table_name="order_events"`. This is the engine's table. The table name should be passed via environment variable or event payload, but currently it's hardcoded.
2. **No mechanism to pass engine table name**: The Lambda function does not receive the engine's `order_events` table name via environment variable or step function input.

---

### 1.7 confirmation module (`/home/gary/project/repos/temp/iac-ci/src/confirmation/`)

**Status: FULLY IMPLEMENTED**

| File | Purpose | State |
|---|---|---|
| `post_handler.py` | Lambda (`iac-ci-post-confirmation`) | Complete |
| `check_handler.py` | Lambda (`iac-ci-check-confirmation`) | Complete |
| `expired_handler.py` | Lambda (`iac-ci-confirmation-expired`) | Complete |

**post_handler.py** creates a confirmation record in DynamoDB with TTL, generates a `confirmation_id`, and posts a PR comment asking for confirmation with the syntax `confirm <action> <confirmation_id>`.

**check_handler.py** searches PR comments for a matching `confirm <action> <confirmation_id>` text. Uses `find_comment_by_tag()` which searches the body text of PR comments.

**expired_handler.py** updates the confirmation PR comment to show expiry status.

**Tests:** No dedicated test file found. Confirmation flow is partially tested via the command grammar tests (confirm parsing).

**TODOs/Gaps:**
1. Missing dedicated unit tests for confirmation handlers.

---

### 1.8 config module (`/home/gary/project/repos/temp/iac-ci/src/config/`)

**Status: FULLY IMPLEMENTED**

| File | Purpose | State |
|---|---|---|
| `settings.py` | Thin wrapper around `dynamo.get_repo_settings()` | Complete |
| `global_config.py` | Parses `.iac_ci/config.yaml` (global) | Complete |
| `folder_config.py` | Parses per-folder `.iac_ci/config.yaml` with defaults | Complete |

**Tests:** `test_config.py` covers config loading with YAML fixtures (`global_config_v1.yaml`, `folder_config_v1.yaml`).

**TODOs/Gaps:** None identified.

---

### 1.9 common module (`/home/gary/project/repos/temp/iac-ci/src/common/`)

**Status: FULLY IMPLEMENTED**

| File | Purpose | State |
|---|---|---|
| `models.py` | Core dataclasses (Command, Order, JobPayload, etc.) | Complete |
| `dynamo.py` | DynamoDB helpers (settings, confirmations, order_events) | Complete |
| `s3.py` | S3 helpers (head_object, get_json) | Complete |
| `github.py` | GitHubClient class (full CRUD, search tags, pagination) | Complete |
| `ssm.py` | SSM get_parameter, get_github_token | Complete |
| `serialization.py` | b64 encode/decode helpers | Complete |
| `logging.py` | Structured JSON logger | Complete |

**models.py key structures:**

```python
@dataclass
class Order:
    order_name: str
    cmds: list[str]
    timeout: int
    git_folder: Optional[str] = None
    env_vars: Optional[dict[str, str]] = None
    ssm_paths: Optional[list[str]] = None
    secret_manager_paths: Optional[list[str]] = None
    use_lambda: bool = True          # <-- ENGINE NOW EXPECTS execution_target
    queue_id: Optional[str] = None
    dependencies: Optional[list[str]] = None
    must_succeed: bool = True

@dataclass
class JobPayload:
    git_repo: str
    pr_number: Optional[int] = None
    issue_number: Optional[int] = None
    git_token_location: str = ""
    username: str = ""
    flow_label: str = "exec"
    job_timeout: int = 1800
    orders: list[Order] = field(default_factory=list)

@dataclass
class RepoSettings:
    trigger_id: str
    repo_name: str
    git_url: str
    ssh_url: str = ""
    ssm_ssh_key: str = ""
    ssm_iac_ci_github_token: str = ""
    s3_bucket_tmp: str = ""
    remote_stateful_bucket: str = ""
    secret: str = ""
    aws_default_region: str = "us-east-1"
    engine_api_url: str = ""
    engine_webhook_secret: str = ""
```

**dynamo.py** contains three table accessors:
- `get_repo_settings(trigger_id, table_name="iac-ci-settings")` -- reads from iac-ci's own settings table
- `create_confirmation(...)` / `get_confirmation(...)` / `mark_confirmed(...)` / `update_confirmation_comment_id(...)` -- reads/writes iac-ci's confirmations table
- `get_order_events(trace_id, table_name="order_events")` -- reads from engine's order_events table (read-only)

**github.py** implements `GitHubClient` with:
- `find_comment_by_tag(tag)` -- paginated search through all PR comments
- `upsert_comment(body, tag)` -- find-or-create by tag
- `delete_and_repost(body, tag)` -- delete all matching, post new
- `cleanup_comments(tag_prefix)` -- delete transient comments
- `get_pr_head_sha()` -- returns HEAD commit SHA
- `generate_search_tag(repo_name, pr_number)` -- `iac-ci:::tag::{md5_hash}`

**Tests:** `test_models.py` covers Command validation, FolderConfig defaults, JobPayload serialization, WebhookInfo, and Serialization roundtrips.

**TODOs/Gaps:**
1. **`use_lambda` vs `execution_target`**: The `Order` dataclass uses `use_lambda: bool = True`. The engine now expects `execution_target: str` with values `"lambda"`, `"codebuild"`, or `"ssm"`. This is a critical mismatch.
2. **`JobPayload.to_dict()` serializes `use_lambda`** (line 152): `od["use_lambda"] = order.use_lambda`. The engine may still accept `use_lambda` for backward compatibility, but this should be verified.

---

## 2. Integration Points with aws-execution-engine

### 2.1 Submit Interface (iac-ci -> engine)

**Location:** `/home/gary/project/repos/temp/iac-ci/src/submit/handler.py`

**Protocol:** HTTP POST to `engine_api_url` with JSON body `{"job_parameters_b64": "<base64>"}` and `X-Hub-Signature-256` HMAC header.

**Engine endpoint:** `POST /init` on the engine's API Gateway.

**Flow:**
```
iac-ci submit Lambda
  -> base64-encode(json.dumps(job_payload))
  -> HMAC-SHA256 sign
  -> POST engine_api_url {"job_parameters_b64": "..."}
  -> parse response: {run_id, trace_id, done_bucket, done_key}
```

**Engine response fields used by iac-ci:**
- `run_id` -- stored in Step Function state for later use
- `trace_id` -- used by render module to query order_events
- `done_bucket` -- used by poll module to check completion
- `done_key` -- used by poll module to check completion

### 2.2 Poll Interface (iac-ci -> engine S3 done bucket)

**Location:** `/home/gary/project/repos/temp/iac-ci/src/poll/handler.py`

**Protocol:** S3 HeadObject then GetObject on `done_bucket/done_key`.

**Engine's done file format:**
```json
{
  "status": "succeeded/failed/timed_out",
  "summary": {
    "succeeded": 3,
    "failed": 1,
    "timed_out": 0
  }
}
```

**S3 path:** `s3://<done-bucket>/<run_id>/done`

### 2.3 Event Reader Interface (iac-ci -> engine DynamoDB)

**Location:** `/home/gary/project/repos/temp/iac-ci/src/render/event_reader.py` and `/home/gary/project/repos/temp/iac-ci/src/common/dynamo.py`

**Protocol:** DynamoDB Query on engine's `order_events` table with `KeyConditionExpression: trace_id = :trace_id`.

**Engine's order_events table schema (from ARCHITECTURE.md):**
- PK: `trace_id`
- SK: `order_name:epoch`
- GSI PK: `order_name`, GSI SK: `epoch`
- TTL: 90 days

**iac-ci queries by trace_id**, paginates with `LastEvaluatedKey`, and groups events by order_name extracted from the SK.

### 2.4 IAM Cross-Access

**Location:** `/home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/iam.tf`

The Lambda IAM policy has conditional engine access:

```hcl
# Engine dependencies (only added when ARNs are provided)
var.order_events_table_arn != "" ? [{
  Effect   = "Allow"
  Action   = ["dynamodb:Query"]
  Resource = var.order_events_table_arn
}] : [],
var.done_bucket_arn != "" ? [{
  Effect = "Allow"
  Action = ["s3:GetObject", "s3:HeadObject"]
  Resource = "${var.done_bucket_arn}/*"
}] : [],
```

Both `order_events_table_arn` and `done_bucket_arn` default to `""` in `/home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/variables.tf`, meaning engine access is disabled unless explicitly configured.

### 2.5 Integration Dependency Summary

| iac-ci Component | Depends On | Engine Resource | Access Method |
|---|---|---|---|
| submit/handler.py | engine_api_url | API Gateway `POST /init` | HTTP POST |
| submit/handler.py | engine_webhook_secret | HMAC validation | Shared secret |
| poll/handler.py | done_bucket, done_key | S3 done bucket | S3 GetObject/HeadObject |
| render/event_reader.py | trace_id | DynamoDB order_events table | DynamoDB Query |
| iam.tf | order_events_table_arn | DynamoDB order_events table | IAM policy |
| iam.tf | done_bucket_arn | S3 done bucket | IAM policy |

---

## 3. Data Flow Documentation

### 3.1 Webhook -> Step Function

```
GitHub webhook POST /webhook/{trigger_id}
  -> API Gateway
  -> iac-ci-trigger-stepf Lambda (webhook/handler.py)
     detect_event_source(event)
     body = extract raw body (JSON or base64)
     verify_webhook_signature(secret, body, sig)
     webhook_info = parse_github_event(body, event_type)
     sfn_client.start_execution(
       stateMachineArn=STATE_MACHINE_ARN,
       input=json.dumps({
         "webhook_info": asdict(webhook_info),
         "settings": asdict(repo_settings),
       })
     )
```

**WebhookInfo dataclass (passed through Step Function):**
```python
{
    "event_type": "issue_comment",    # or "pull_request", "issues"
    "action": "created",               # or "opened", "synchronize"
    "repo_name": "org/repo",
    "pr_number": 42,
    "issue_number": null,
    "comment_body": "plan iac-ci terraform/vpc",
    "username": "user",
    "commit_hash": "abc123...",
    "trigger_id": "xyz789"
}
```

### 3.2 Step Function State Flow

```
ParseCommand -> RouteAction -> [
  destroy -> PostDestroyConfirmation -> Wait -> CheckDestroyConfirmation -> [confirmed: ValidateAndBuild | expired: ConfirmationExpired -> Done]
  apply   -> PostApplyConfirmation  -> Wait -> CheckApplyConfirmation  -> [confirmed: ValidateAndBuild | expired: ConfirmationExpired -> Done]
  plan/report/drift/costs/pipeline -> ValidateAndBuild
] -> SubmitToEngine -> PollForDone -> [
  done: RenderPR -> Done
  timed_out: RenderTimeout -> Done
  default: WaitBeforePoll -> PollForDone (loop)
]
```

### 3.3 ParseCommand Output (added to event)

```python
{
    "action": "plan",         # or apply, destroy, drift, report, costs, pipeline, confirm, noop
    "folders": ["terraform/vpc"],
    "pipeline_name": null,
    "report_name": null,
    "confirmation_id": null,
    "all_flag": false,
    "confirm_action": null,
}
```

### 3.4 ValidateAndBuild Output (added to event)

```python
{
    "job_payload": {
        "git_repo": "org/repo",
        "pr_number": 42,
        "git_token_location": "aws:::ssm:/iac-ci/github-token",
        "username": "user",
        "flow_label": "plan",
        "job_timeout": 1800,
        "orders": [
            {
                "order_name": "terraform/vpc",
                "cmds": [
                    "tofu init",
                    "tofu validate",
                    "tofu fmt -check",
                    "tofu plan -out=plan.out",
                    "tfsec .",
                    "infracost breakdown --path=."
                ],
                "timeout": 300,
                "use_lambda": true,       # <-- field name mismatch with engine
                "must_succeed": true,
                "git_folder": "terraform/vpc",
                "queue_id": "terraform-vpc-0",
            }
        ]
    },
    "apply_wait_seconds": 60,
    "destroy_wait_seconds": 120,
    "poll_interval": 30,
}
```

### 3.5 SubmitToEngine Output (added to event)

```python
{
    "run_id": "uuid-from-engine",
    "trace_id": "hex-from-engine",
    "done_bucket": "iac-ci-done-xxxxx",
    "done_key": "uuid-from-engine/done",
}
```

### 3.6 PollForDone Output (added to event)

```python
{
    "done": true,           # or false
    "timed_out": false,     # true if job_timeout exceeded
    "done_result": {        # only present when done=true
        "status": "succeeded",
        "summary": {"succeeded": 3, "failed": 0, "timed_out": 0}
    }
}
```

---

## 4. DynamoDB Schema

### 4.1 iac-ci-settings Table

**Terraform:** `/home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/dynamodb.tf`

```hcl
resource "aws_dynamodb_table" "settings" {
  name         = "${var.project_name}-settings"    # "iac-ci-settings"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "trigger_id"

  attribute {
    name = "trigger_id"
    type = "S"
  }
}
```

**Schema (from code in `dynamo.py` and `models.py`):**

| Attribute | Type | Source |
|---|---|---|
| `trigger_id` (PK) | S | Assigned during registration |
| `repo_name` | S | e.g. "org/repo" |
| `git_url` | S | HTTPS clone URL |
| `ssh_url` | S | SSH clone URL |
| `ssm_ssh_key` | S | SSM path to SSH private key |
| `ssm_iac_ci_github_token` | S | SSM path to GitHub token |
| `s3_bucket_tmp` | S | Temp S3 bucket name |
| `remote_stateful_bucket` | S | TF state bucket name |
| `secret` | S | Webhook HMAC secret |
| `aws_default_region` | S | AWS region |
| `engine_api_url` | S | Engine API Gateway URL |
| `engine_webhook_secret` | S | Engine HMAC secret |

**Population:** Via `/home/gary/project/repos/temp/iac-ci/scripts/register_repo.sh` (AWS CLI DynamoDB put-item).

### 4.2 iac-ci-confirmations Table

**Terraform:** `/home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/dynamodb.tf`

```hcl
resource "aws_dynamodb_table" "confirmations" {
  name         = "${var.project_name}-confirmations"    # "iac-ci-confirmations"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "confirmation_id"

  attribute {
    name = "confirmation_id"
    type = "S"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }
}
```

**Schema (from code in `dynamo.py`):**

| Attribute | Type | Source |
|---|---|---|
| `confirmation_id` (PK) | S | `uuid.uuid4().hex[:8]` |
| `action` | S | "apply" or "destroy" |
| `folders` | L | List of folder paths |
| `pr_number` | N | PR number |
| `repo_name` | S | "org/repo" |
| `owner` | S | GitHub org/user |
| `trigger_id` | S | From settings |
| `webhook_info_b64` | S | Base64-encoded webhook info |
| `created_at` | N | Epoch timestamp |
| `expires_at` | N | Epoch + wait_seconds |
| `confirmed` | BOOL | Default false, set true on confirm |
| `comment_id` | N | PR comment ID (added after posting) |
| `ttl` | N | expires_at + 60 |

### 4.3 order_events Table (Engine's Table, Read-Only)

**Defined in engine, not in iac-ci Terraform.**

**Schema (from engine's ARCHITECTURE.md and iac-ci's `dynamo.py`):**

| Attribute | Type | Notes |
|---|---|---|
| `trace_id` (PK) | S | Shared across entire run |
| `order_name:epoch` (SK) | S | Composite sort key |
| GSI PK: `order_name` | S | |
| GSI SK: `epoch` | N | |
| TTL | N | 90 days |

**iac-ci access pattern:** Query by `trace_id` only (no GSI usage). Code in `dynamo.py` line 129:
```python
KeyConditionExpression=Key("trace_id").eq(trace_id)
```

---

## 5. S3 Bucket Structure

### 5.1 iac-ci S3 Usage

iac-ci does **not create its own S3 buckets**. It interacts with:

1. **Engine's Done Bucket** (read-only):
   - Path: `s3://<done-bucket>/<run_id>/done`
   - Content: JSON with `{status, summary}`
   - Access: HeadObject + GetObject via poll/handler.py

2. **RepoSettings `s3_bucket_tmp`** (not directly used in new code):
   - Referenced in `RepoSettings` model but no current code writes to it
   - Was used by original system for artifact storage

### 5.2 Engine's S3 Buckets (Reference)

From engine's CLAUDE.md:

1. **Internal Bucket** (`iac-ci-internal-${hash}`, 1-day lifecycle):
   - `tmp/exec/<run_id>/<order_num>/exec.zip` -- execution packages
   - `tmp/callbacks/runs/<run_id>/<order_num>/result.json` -- worker callbacks

2. **Done Bucket** (`iac-ci-done-${hash}`, 1-day lifecycle):
   - `<run_id>/done` -- completion marker (read by iac-ci)

3. **State Bucket** (permanent):
   - TF state files + teardown archive

---

## 6. Infrastructure State

### 6.1 Terraform Module Structure

```
/home/gary/project/repos/temp/iac-ci/infra/
  bootstrap/
    main.tf          -- S3 state bucket (local TF state, versioning, encryption)
    variables.tf     -- project_name, aws_region
    outputs.tf       -- bucket_name
    versions.tf      -- terraform >= 1.5
  deploy/
    main.tf          -- Root module calling ecr and iac_ci modules
    variables.tf     -- project_name ("iac-ci"), image_tag, aws_region, tags
    outputs.tf       -- ecr_repo_url, webhook_url, state_machine_arn, table names
    versions.tf      -- terraform >= 1.5, aws >= 5.0
    modules/
      ecr/
        main.tf      -- ECR repo with lifecycle (keep 10 images)
        variables.tf -- project_name, tags
        outputs.tf   -- repo_url
      iac_ci/
        main.tf      -- Constructs Lambda/SFN ARNs to avoid circular deps
        lambdas.tf   -- 11 Lambda functions via for_each
        dynamodb.tf  -- 2 tables (settings, confirmations)
        api_gateway.tf -- HTTP API, POST /webhook/{trigger_id}
        step_function.tf -- Full SFN definition
        iam.tf       -- Lambda role, SFN role, conditional engine access
        variables.tf -- project_name, ecr_image_uri, engine ARNs
        outputs.tf   -- All resource names/ARNs
```

### 6.2 Lambda Functions (11 total)

From `/home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/lambdas.tf`:

| Lambda Name | Handler | Purpose |
|---|---|---|
| `trigger-stepf` | `src.webhook.handler.handler` | Webhook receiver |
| `parse-command` | `src.command.handler.handler` | Command parsing |
| `validate-and-build` | `src.package.handler.handler` | Job payload builder |
| `build-cost-query` | `src.package.handler.handler` | Cost query builder (same handler as validate-and-build) |
| `submit-to-engine` | `src.submit.handler.handler` | Engine submission |
| `poll-done` | `src.poll.handler.handler` | Done polling |
| `render-pr` | `src.render.handler.handler` | PR comment rendering |
| `render-timeout` | `src.render.timeout_handler.handler` | Timeout rendering |
| `post-confirmation` | `src.confirmation.post_handler.handler` | Post confirmation prompt |
| `check-confirmation` | `src.confirmation.check_handler.handler` | Check confirmation |
| `confirmation-expired` | `src.confirmation.expired_handler.handler` | Handle expiry |

**Note:** `build-cost-query` shares the same handler as `validate-and-build`. Both call `src.package.handler.handler`. This may be intentional (the handler routes based on action type in the event), or it may be an oversight where `build-cost-query` should have its own handler for cost-specific logic.

### 6.3 API Gateway

- HTTP API with `POST /webhook/{trigger_id}` route
- Lambda integration with `trigger-stepf`
- `$default` stage with auto-deploy

### 6.4 Step Function

Full definition in step_function.tf. Implements the flow documented in section 3.2. Uses `SecondsPath` for dynamic wait times from event data (`$.destroy_wait_seconds`, `$.apply_wait_seconds`, `$.poll_interval`).

### 6.5 CI/CD

**Install workflow:** `/home/gary/project/repos/temp/iac-ci/.github/workflows/install.yml`
- `workflow_dispatch` trigger with inputs: `aws_region`, `state_bucket_name`, `image_tag`
- Steps: checkout, AWS creds, Terraform, bootstrap, ECR (targeted apply), Docker build/push, full apply, archive, summary

**Test workflow:** `/home/gary/project/repos/temp/iac-ci/.github/workflows/test.yml`
- Runs unit tests via Docker (`Dockerfile.test`)

---

## 7. Gap Analysis

### 7.1 CRITICAL: `use_lambda` vs `execution_target` Field Mismatch

**Severity: HIGH -- Will cause runtime failure or unexpected behavior**

**Problem:** iac-ci's `Order` model uses a boolean `use_lambda: bool = True` field. The engine has evolved to use `execution_target: str` with values `"lambda"`, `"codebuild"`, or `"ssm"`. Default is `"codebuild"`.

**Affected files:**
- `/home/gary/project/repos/temp/iac-ci/src/common/models.py` line 108: `use_lambda: bool = True`
- `/home/gary/project/repos/temp/iac-ci/src/common/models.py` lines 151-152: `od["use_lambda"] = order.use_lambda` in `to_dict()`
- `/home/gary/project/repos/temp/iac-ci/src/package/cmd_resolver.py`: Sets `use_lambda=False` for apply/destroy
- `/home/gary/project/repos/temp/iac-ci/src/package/job_builder.py`: Uses `use_lambda` from resolver output

**Engine expectation (from `/home/gary/project/repos/temp/aws-execution-engine/docs/VARIABLES.md`):**
```
execution_target: "lambda" | "codebuild" | "ssm" (default: "codebuild")
```

**Fix required:** Replace `use_lambda: bool = True` with `execution_target: str = "lambda"` in the `Order` dataclass. Update `cmd_resolver.py` to set `execution_target="codebuild"` for apply/destroy and `execution_target="lambda"` for plan/drift/report. Update `to_dict()` to serialize `execution_target` instead of `use_lambda`.

**Note:** The engine may still accept `use_lambda` for backward compatibility, but this should be verified. The engine's VARIABLES.md no longer documents `use_lambda`.

### 7.2 CRITICAL: Submit URL Path Missing

**Severity: HIGH -- Will cause HTTP 404 if engine_api_url lacks /init suffix**

**Problem:** `/home/gary/project/repos/temp/iac-ci/src/submit/handler.py` line 41 POSTs directly to `engine_api_url` without appending `/init`.

**Engine expects:** `POST /init` (from engine's README.md and ARCHITECTURE.md).

**Current code:**
```python
resp = requests.post(
    engine_api_url,     # e.g. "https://xxx.execute-api.region.amazonaws.com"
    ...
)
```

**If `engine_api_url` is stored as the base URL** (without `/init`), this request will go to the root path which has no route in the engine's API Gateway.

**Fix options:**
1. Ensure `engine_api_url` in iac-ci-settings always includes `/init` suffix
2. Or append `/init` in the code: `requests.post(f"{engine_api_url}/init", ...)`
3. Document the expected format in `register_repo.sh`

**Note:** `register_repo.sh` uses `--engine-api-url` parameter but does not validate or document whether it should include the path.

### 7.3 HIGH: Hardcoded DynamoDB Table Names

**Severity: MEDIUM-HIGH -- Works in default deployments but breaks with custom naming**

**Locations:**
- `/home/gary/project/repos/temp/iac-ci/src/common/dynamo.py` line 23: `table_name: str = "iac-ci-settings"`
- `/home/gary/project/repos/temp/iac-ci/src/common/dynamo.py` line 59: `table_name: str = "iac-ci-confirmations"`
- `/home/gary/project/repos/temp/iac-ci/src/common/dynamo.py` line 123: `table_name: str = "order_events"`
- `/home/gary/project/repos/temp/iac-ci/src/render/event_reader.py` line 10: `table_name: str = "order_events"`

**Problem:** All table names are hardcoded as function parameter defaults. The Lambda functions do not receive table names via environment variables. The Terraform in `lambdas.tf` defines the Lambda functions via `for_each` but does not set environment variables for table names.

**Fix required:** Add environment variables to the Lambda configuration in Terraform (`SETTINGS_TABLE_NAME`, `CONFIRMATIONS_TABLE_NAME`, `ORDER_EVENTS_TABLE_NAME`), and update the handler code to read from `os.environ` instead of hardcoded defaults.

### 7.4 HIGH: Missing Lambda Environment Variables

**Severity: HIGH -- Multiple Lambdas cannot locate AWS resources**

**Problem:** The `lambdas.tf` creates 11 Lambda functions via `for_each` but the environment variables are not documented in the analyzed files. Key missing environment variables:

| Variable | Needed By | Purpose |
|---|---|---|
| `SETTINGS_TABLE_NAME` | webhook/handler.py | Read repo settings |
| `CONFIRMATIONS_TABLE_NAME` | confirmation handlers | Read/write confirmations |
| `ORDER_EVENTS_TABLE_NAME` | render/handler.py | Read engine order_events |
| `DONE_BUCKET_NAME` | poll/handler.py | Poll for completion |
| `STATE_MACHINE_ARN` | webhook/handler.py | Start Step Function |
| `ENGINE_API_URL` | submit/handler.py | Post to engine (or from settings) |

**Note:** Some of these may be passed via the Step Function event payload (e.g., settings are loaded in webhook handler and passed through), but `STATE_MACHINE_ARN` must be an environment variable since the webhook Lambda is the entry point.

### 7.5 MEDIUM: No Test Coverage for submit, poll, confirmation Modules

**Severity: MEDIUM**

**Problem:** The following modules have no dedicated unit tests:
- `src/submit/handler.py` -- critical integration point
- `src/poll/handler.py` -- critical polling logic
- `src/confirmation/post_handler.py`
- `src/confirmation/check_handler.py`
- `src/confirmation/expired_handler.py`

Existing tests cover: webhook (comprehensive), command (comprehensive), grammar (comprehensive), validator (comprehensive), job_builder (comprehensive), cmd_resolver (comprehensive), config (adequate), models (adequate), formatters (comprehensive).

### 7.6 MEDIUM: build-cost-query Lambda Shares Handler with validate-and-build

**Severity: MEDIUM -- Potentially incorrect routing**

**Problem:** In `lambdas.tf`, both `validate-and-build` and `build-cost-query` Lambdas point to `src.package.handler.handler`. The Step Function routes `costs` action to `ValidateAndBuild` state (not `BuildCostQuery`).

**Analysis:** The `package/handler.py` function dispatches based on `event["action"]`:
- If action is `costs`, it calls `build_cost_payload()`
- If action is `pipeline`, it calls `build_pipeline_payload()`
- Otherwise, it calls `build_job_payload()`

Since the Step Function routes `costs` to `ValidateAndBuild` (which calls `validate-and-build` Lambda), and `validate-and-build` Lambda handles the `costs` action internally, the `build-cost-query` Lambda appears unused.

**Fix:** Either remove the `build-cost-query` Lambda definition or create a separate Step Function state that routes costs to it. Alternatively, document that `build-cost-query` is intentionally unused (keeping it as a reserved slot for future separation).

### 7.7 MEDIUM: DESIGN.md vs Implementation Discrepancies

**Severity: LOW-MEDIUM -- Documentation drift**

1. **DESIGN.md** shows a `BuildCostQuery` state in the Step Function, but `step_function.tf` routes `costs` directly to `ValidateAndBuild`.

2. **CLAUDE.md** (project level) states "Rewrite in progress. Design docs are complete. Implementation has not started." -- this is outdated since implementation clearly exists across all modules.

3. **CLAUDE.md** (project level) documents `engine/` as a subdirectory, but the engine has moved to `/home/gary/project/repos/temp/aws-execution-engine/` as a separate repo. The `engine/` subdirectory still exists in the iac-ci repo with the original engine code.

4. **engine/ VARIABLES.md** in the iac-ci repo still documents `use_lambda` field, while the standalone aws-execution-engine VARIABLES.md documents `execution_target`.

### 7.8 LOW: Stale engine/ Subdirectory

**Severity: LOW -- Confusion risk**

**Problem:** The iac-ci repo still contains `/home/gary/project/repos/temp/iac-ci/engine/` with the original engine code, docs, and `CLAUDE.md`. Meanwhile, the engine has been extracted to `/home/gary/project/repos/temp/aws-execution-engine/` with updated code (SSM support, execution_target, etc.).

**Risk:** Developers may reference the stale `engine/` docs which still use `use_lambda` naming and lack SSM support documentation.

### 7.9 LOW: register_repo.sh Missing Validation

**Severity: LOW**

**Location:** `/home/gary/project/repos/temp/iac-ci/scripts/register_repo.sh`

**Problem:** The script registers a repo in iac-ci-settings DynamoDB but does not validate:
- Whether `engine_api_url` includes the `/init` path
- Whether the engine is reachable
- Whether the `engine_webhook_secret` matches the engine's configuration

### 7.10 LOW: No Integration Tests

**Severity: LOW -- Expected at this stage**

**Problem:** `/home/gary/project/repos/temp/iac-ci/tests/integration/` exists but contains no test files. Only smoke tests (post-deploy) and unit tests exist.

### 7.11 SUMMARY: Missing SSM Execution Target Support

**Severity: LOW-MEDIUM -- Feature gap, not a bug**

**Problem:** The engine now supports SSM Run Command as a third execution target (`POST /ssm`), but iac-ci has no concept of SSM orders. The `Order` model has `ssm_paths` and `secret_manager_paths` fields (for credential fetching), but no `ssm_targets` field or `ssm_document_name` field needed for SSM execution.

This is likely intentional -- iac-ci is focused on IaC (Terraform/Tofu) operations which use Lambda and CodeBuild. SSM support would be for a future "server configuration" layer on top of the engine.

---

## 8. Original System Comparison

### 8.1 Key Architectural Differences

| Aspect | Original (.original/) | New (src/) |
|---|---|---|
| Architecture | Monolithic Lambda + Step Function | 11 specialized Lambdas + Step Function |
| Command parsing | In webhook handler (`_eval_iac_action`) | Separate grammar module |
| Config resolution | In webhook handler (`_clone_and_get_iac_folders_configs`) | Separate config + package modules |
| PR comment management | `PlatformReporter` class hierarchy | `GitHubClient` class with search tags |
| Engine integration | Direct DynamoDB/S3/CodeBuild calls | HTTP API to separate engine |
| Testing | No unit tests visible | Comprehensive pytest suite |
| IaC execution | Tightly coupled to CodeBuild/Lambda | Abstracted via engine API |

### 8.2 Preserved Patterns from Original

1. **Search tag pattern**: `iac-ci:::tag::{md5_hash}` -- preserved from `.original/src/iac_ci/common/orders.py` `set_search_tag()`.
2. **Comment upsert flow**: Find by tag -> delete-and-repost -- preserved from `.original/src/main_pr.py` `_delete_and_add_comment()`.
3. **Collapsible details sections**: `<details><summary>` pattern -- preserved from `.original/src/main_pr.py` `_get_tf_md()`.
4. **Folder-based config**: `.iac_ci/config.yaml` per folder -- preserved from original webhook flow.
5. **Action commands**: plan, apply, destroy, report, drift -- preserved and expanded.

### 8.3 New in Rewrite (Not in Original)

1. **Confirmation flow** with double-positive for apply/destroy
2. **Pipeline execution** (`exec pipeline iac-ci <name>`)
3. **Cost reports** via AWS Cost Explorer
4. **Decoupled engine** via HTTP API (was tightly coupled)
5. **Comprehensive test suite** (40+ unit tests)
6. **Formatter registry** with pluggable formatters
7. **Structured logging** (JSON format)

---

## 9. Quick Reference: File-to-Function Map

| File Path | Key Functions/Classes |
|---|---|
| `src/webhook/handler.py` | `handler(event, context)` |
| `src/webhook/parse_event.py` | `detect_event_source(event)`, `parse_github_event(body, event_type)` |
| `src/webhook/validate.py` | `verify_webhook_signature(secret, payload, signature)` |
| `src/command/handler.py` | `handler(event, context)` |
| `src/command/grammar.py` | `parse_command(text)` -> `Command` |
| `src/command/validator.py` | `validate_command(cmd, global_config, folder_configs)` |
| `src/package/handler.py` | `handler(event, context)`, `_discover_all_folders()` |
| `src/package/job_builder.py` | `build_job_payload()`, `build_pipeline_payload()`, `build_cost_payload()` |
| `src/package/cmd_resolver.py` | `resolve_commands(action, folder_config)` -> `{cmds, use_lambda, timeout}` |
| `src/package/cost_query.py` | `build_cost_query(config)` -> CE query dict |
| `src/package/git_clone.py` | `clone_repo()`, `read_file()`, `cleanup()` |
| `src/submit/handler.py` | `handler(event, context)` -> POST to engine |
| `src/poll/handler.py` | `handler(event, context)` -> S3 HeadObject/GetObject |
| `src/render/handler.py` | `handler(event, context)` -> PR comment |
| `src/render/event_reader.py` | `read_events(trace_id)`, `extract_event_by_type(events, type)` |
| `src/render/timeout_handler.py` | `handler(event, context)` -> timeout PR comment |
| `src/confirmation/post_handler.py` | `handler(event, context)` -> create confirmation |
| `src/confirmation/check_handler.py` | `handler(event, context)` -> check confirmation |
| `src/confirmation/expired_handler.py` | `handler(event, context)` -> mark expired |
| `src/config/settings.py` | `get_settings(trigger_id)` -> `RepoSettings` |
| `src/config/global_config.py` | `parse_global_config(yaml_str)` -> `GlobalConfig` |
| `src/config/folder_config.py` | `parse_folder_config(yaml_str, defaults)` -> `FolderConfig` |
| `src/common/models.py` | `Command`, `Order`, `JobPayload`, `WebhookInfo`, `RepoSettings`, etc. |
| `src/common/dynamo.py` | `get_repo_settings()`, `create_confirmation()`, `get_order_events()` |
| `src/common/s3.py` | `head_object()`, `get_json()` |
| `src/common/github.py` | `GitHubClient`, `generate_search_tag()`, `verify_webhook_signature()` |
| `src/common/ssm.py` | `get_parameter()`, `get_github_token()` |
| `src/common/serialization.py` | `b64_encode()`, `b64_decode()`, `json_b64_encode()`, `json_b64_decode()` |
| `src/common/logging.py` | `get_logger(name)` -> structured JSON logger |

---

## 10. Priority Action Items

### P0 (Must fix before integration testing)

1. **Replace `use_lambda` with `execution_target`** in `Order` model, `cmd_resolver.py`, `job_builder.py`, and `to_dict()` serialization.
2. **Fix submit URL**: Either ensure `engine_api_url` in settings includes `/init`, or append it in `submit/handler.py`.
3. **Add Lambda environment variables** in `lambdas.tf` for table names and resource ARNs (at minimum: `SETTINGS_TABLE_NAME`, `CONFIRMATIONS_TABLE_NAME`, `STATE_MACHINE_ARN`).

### P1 (Should fix before production)

4. **Pass `ORDER_EVENTS_TABLE_NAME`** to render Lambda via environment variable instead of hardcoded default.
5. **Add unit tests** for submit, poll, and confirmation modules.
6. **Resolve `build-cost-query` Lambda** -- either use it or remove it.

### P2 (Nice to have)

7. **Update CLAUDE.md** to reflect current state (implementation exists, engine moved to separate repo).
8. **Clean up stale `engine/` subdirectory** or add a README pointing to the new location.
9. **Add `register_repo.sh` validation** for `engine_api_url` format.
10. **Add integration tests.**
