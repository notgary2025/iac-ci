# ACTION: iac-ci <-> aws-execution-engine Integration

**Status:** Neither system can talk to the other end-to-end today.
**Blocking issues:** 7 critical/high bugs prevent any successful cross-system execution.

---

## Phase 0 — Engine-Internal Blockers (fix in aws-execution-engine first)

These block ALL execution, even without iac-ci in the picture.

### 0.1 CRITICAL: order_events table schema mismatch

**Bug:** Terraform creates the table with `hash_key = "pk"`, but ALL Python code (both repos) queries on `trace_id`.
Every DynamoDB query against this table will fail with `ValidationException` in production.
Tests mask this because moto fixtures create the table with `trace_id` as PK.

**Fix:** `infra/02-deploy/dynamodb.tf` line 20 — change `hash_key = "pk"` to `hash_key = "trace_id"`.

**Files:** `aws-execution-engine/infra/02-deploy/dynamodb.tf`

### 0.2 CRITICAL: SOPS private key not persisted

**Bug:** `_generate_age_key()` in `sops.py` creates a temporary age keypair in Lambda `/tmp`. When init_job exits, the private key is gone. Workers cannot decrypt any SOPS bundle.

**Fix:** Implement the plan in `aws-execution-engine/TODO/sops-key-ssm-storage.md`:
- init_job: write private key to SSM at `/iac-ci/sops-keys/<run_id>/<order_num>`
- Worker: read from SSM before decrypt, set `SOPS_AGE_KEY_FILE`
- Add `ssm:GetParameter` to worker IAM role

**Files:** `aws-execution-engine/src/common/sops.py`, `src/worker/run.py`, `infra/02-deploy/iam.tf`

### 0.3 HIGH: Missing dynamodb:Scan IAM permission

**Bug:** `get_all_orders()` uses `table.scan()` but orchestrator IAM only grants `dynamodb:Query`.
Will throw `AccessDeniedException` in production.

**Fix (quick):** Add `dynamodb:Scan` to orchestrator policy.
**Fix (proper):** Add GSI on `run_id` + `order_num`, change `get_all_orders()` to use `query()`.

**Files:** `aws-execution-engine/infra/02-deploy/iam.tf`, `src/common/dynamodb.py`

---

## Phase 1 — Cross-System Contract Fixes (fix in iac-ci)

These are field-name and format mismatches that will cause silent failures.

### 1.1 CRITICAL: `done_endpt` response field mismatch

**Bug:** Engine returns `{"done_endpt": "s3://bucket/run_id/done"}`.
iac-ci expects `{"done_bucket": "...", "done_key": "..."}` as separate fields.
Result: `done_bucket` and `done_key` will always be empty strings, poll loop runs until timeout.

**Fix:** Parse the `done_endpt` URI in `submit/handler.py`:
```python
done_endpt = result.get("done_endpt", "")
if done_endpt.startswith("s3://"):
    parts = done_endpt[5:].split("/", 1)
    done_bucket, done_key = parts[0], parts[1]
```

**File:** `iac-ci/src/submit/handler.py` lines 68-74

### 1.2 CRITICAL: `event_type` vs `type` field name

**Bug:** Engine writes events with field name `event_type`. iac-ci reads with `ev.get("type")`.
Result: `extract_event_by_type()` will never match any event. All PR comment formatters get no data.

**Fix:** Change `ev.get("type")` to `ev.get("event_type")`.

**File:** `iac-ci/src/render/event_reader.py` line 32

### 1.3 CRITICAL: order_events table name mismatch

**Bug:** iac-ci hardcodes `"order_events"`. Engine deploys table as `"iac-ci-order-events"`.
Result: iac-ci queries a non-existent table.

**Fix:**
1. Add `ORDER_EVENTS_TABLE_NAME` env var to Lambda config in Terraform
2. Read from `os.environ` in `dynamo.py` and `event_reader.py`

**Files:** `iac-ci/src/common/dynamo.py` line 123, `src/render/event_reader.py` line 10, `infra/deploy/modules/iac_ci/lambdas.tf`

### 1.4 HIGH: Missing `/init` path on submit URL

**Bug:** `submit/handler.py` posts to `engine_api_url` without appending `/init`.
If `engine_api_url` is stored as a base URL, the request hits a non-existent route (404).

**Fix:** Append `/init` in code:
```python
url = engine_api_url.rstrip("/") + "/init"
```

**File:** `iac-ci/src/submit/handler.py` line 41

---

## Phase 2 — Correctness & Configuration (both repos)

### 2.1 Migrate `use_lambda` to `execution_target`

**What:** iac-ci sends `use_lambda: true/false`. Engine now uses `execution_target: "lambda"/"codebuild"/"ssm"`.
Engine has backward-compat mapping, so this works today but is fragile.

**Fix (iac-ci):**
- `src/common/models.py`: Replace `use_lambda: bool = True` with `execution_target: str = "lambda"`
- `src/package/cmd_resolver.py`: Set `execution_target="codebuild"` for apply/destroy
- `src/common/models.py` `to_dict()`: Serialize `execution_target` instead of `use_lambda`

### 2.2 Add Lambda environment variables

**What:** iac-ci Lambdas have no env vars for table names, bucket names, or resource ARNs.
Hardcoded defaults won't match deployed resource names.

**Fix:** Add to `iac-ci/infra/deploy/modules/iac_ci/lambdas.tf`:
- `SETTINGS_TABLE_NAME`
- `CONFIRMATIONS_TABLE_NAME`
- `ORDER_EVENTS_TABLE_NAME`
- `STATE_MACHINE_ARN`

### 2.3 Configure IAM cross-account access for iac-ci

**What:** iac-ci needs to read engine's DynamoDB (order_events) and S3 (done bucket).
The IAM module has conditional cross-account support (`engine_orders_table_arn`, etc.) but these aren't wired up.

**Fix:** Set engine resource ARNs as Terraform variables in iac-ci deployment.

**File:** `iac-ci/infra/deploy/modules/iac_ci/iam.tf`, `variables.tf`

---

## Phase 3 — Quality & Security

### 3.1 Coordinate PR comment lifecycle

**What:** Engine posts an initial "Order Summary" PR comment. iac-ci posts a separate final results comment.
They use incompatible search tag formats (`###hex###` vs `iac-ci:::tag::md5`).
Engine comment is orphaned forever.

**Options:**
- **(Recommended)** iac-ci sends `skip_pr_comment: true` in payload; engine skips its PR comment. iac-ci owns the full comment lifecycle.
- Or: Coordinate search tags between both systems.

### 3.2 Implement HMAC validation in engine

**What:** iac-ci sends `X-Hub-Signature-256` header. Engine ignores it.
Anyone can POST jobs to the engine API.

**Fix:** Validate HMAC in `aws-execution-engine/src/init_job/handler.py`.

### 3.3 Add submit error short-circuit in Step Function

**What:** If engine submission fails (HTTP 400/500), iac-ci's Step Function still enters the poll loop and waits until `job_timeout` before rendering a generic timeout message.

**Fix:** Add a `CheckSubmitSuccess` Choice state after `SubmitToEngine` that checks for `submit_error` and routes to `RenderSubmitError`.

**File:** `iac-ci/infra/deploy/modules/iac_ci/step_function.tf`

### 3.4 Add unit tests for untested modules

**Missing tests:**
- `iac-ci/src/submit/handler.py` (critical integration point — 0 tests)
- `iac-ci/src/poll/handler.py` (critical polling logic — 0 tests)
- `iac-ci/src/confirmation/` (all 3 handlers — 0 tests)

### 3.5 Clean up stale `engine/` directory

**What:** `iac-ci/engine/` contains outdated docs from before the engine was extracted to its own repo.
References `process_webhook` (now `init_job`), `use_lambda` (now `execution_target`), etc.

**Fix:** Delete `iac-ci/engine/` and update `iac-ci/CLAUDE.md`.

---

## Open Questions (Need Human Decisions)

| # | Question | Recommendation |
|---|----------|----------------|
| Q1 | Should `engine_api_url` in settings include `/init` or just the base URL? | Base URL only, append `/init` in code |
| Q2 | Should engine validate HMAC signatures? | Yes, implement it |
| Q3 | Should engine post PR comments for iac-ci jobs? | No — add `skip_pr_comment` flag |
| Q4 | Should iac-ci send `commit_hash` to pin the code version? | Yes — low cost, high correctness |
| Q5 | How to resolve order_events `pk` vs `trace_id` in Terraform? | Change TF to `trace_id` |
| Q6 | Should `get_all_orders()` use a GSI instead of Scan? | Yes — add GSI on `run_id` |
| Q7 | Should Step Function short-circuit on submit failure? | Yes — add Choice state |
| Q8 | Who owns the subprocess event file format contract? | Create shared spec document |

---

## Critical Path Summary

```
Engine Phase 0 (parallel)     iac-ci Phase 1 (parallel)
├─ 0.1 Fix TF hash_key        ├─ 1.1 Parse done_endpt
├─ 0.2 Persist SOPS key       ├─ 1.2 Fix event_type field
└─ 0.3 Fix Scan IAM           ├─ 1.3 Fix table name
                               └─ 1.4 Append /init path
         │                              │
         └──────────┬───────────────────┘
                    ▼
           Phase 2 (sequential)
           ├─ 2.1 execution_target migration
           ├─ 2.2 Lambda env vars
           └─ 2.3 IAM cross-account
                    │
                    ▼
           Phase 3 (parallel)
           ├─ 3.1 PR comment coordination
           ├─ 3.2 HMAC auth
           ├─ 3.3 Submit error short-circuit
           ├─ 3.4 Unit tests
           └─ 3.5 Cleanup stale docs
```

Phase 0 and Phase 1 can run in parallel. Phase 2 requires both to be done. Phase 3 requires Phase 2.

---

## Reference Documents

| Document | Lines | Content |
|----------|-------|---------|
| `iac-ci-status.md` | 983 | Complete iac-ci codebase analysis |
| `aws-execution-engine-status.md` | 871 | Complete engine codebase analysis |
| `contract-and-gaps.md` | 948 | Cross-system contract with field-level verification |
