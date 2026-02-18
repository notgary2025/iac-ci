# Cross-System Integration Contract: iac-ci <-> aws-execution-engine

**Generated:** 2026-02-18
**Author:** Contract Architect (cross-referencing both analyst reports + source code verification)

---

## Table of Contents

1. [Cross-Reference of Analyst Documents](#1-cross-reference-of-analyst-documents)
2. [Explicit Contract Definitions](#2-explicit-contract-definitions)
   - [A. Trigger Contract](#a-trigger-contract)
   - [B. Input Contract (Job Payload)](#b-input-contract-job-payload)
   - [C. Output Contract (Init Response)](#c-output-contract-init-response)
   - [D. Done Endpoint Contract](#d-done-endpoint-contract)
   - [E. Event/Order Data Contract](#e-eventorder-data-contract)
   - [F. Credential Contract](#f-credential-contract)
   - [G. Error Contract](#g-error-contract)
   - [H. Timeout Contract](#h-timeout-contract)
   - [I. PR Comment Contract](#i-pr-comment-contract)
3. [Classification Summary Table](#3-classification-summary-table)
4. [Conflict Details](#4-conflict-details)
5. [Integration Test Requirements](#5-integration-test-requirements)
6. [Dependency Diagram](#6-dependency-diagram)
7. [Open Questions](#7-open-questions)

---

## 1. Cross-Reference of Analyst Documents

### 1.1 Agreements Between Analysts

Both analysts agree on the following facts:

| Topic | iac-ci Analyst | Engine Analyst | Agreement |
|-------|---------------|----------------|-----------|
| Engine API route | `POST /init` | `POST /init` via API Gateway | Full agreement |
| Payload encoding | base64 + HMAC-SHA256 | base64 decoding via `Job.from_b64()` | Full agreement on encoding |
| Done endpoint format | `s3://<bucket>/<run_id>/done` with `{status, summary}` | `write_done_endpoint()` produces `{status, summary}` | Full agreement on format |
| order_events table read pattern | Query by `trace_id`, paginated | PK: `trace_id`, SK: `order_name:epoch` | Full agreement on access pattern |
| `use_lambda` vs `execution_target` mismatch | Identified as Gap 7.1 (P0) | Identified in models.py backward compat | Full agreement |
| Stale `iac-ci/engine/` docs | Identified as Gap 7.8 | Identified as naming divergence (12.13) | Full agreement |
| SOPS key gap | Not analyzed (out of scope) | Identified as CRITICAL (12.1) | N/A -- engine-internal issue |

### 1.2 Contradictions Between Analysts

| Topic | iac-ci Analyst Says | Engine Analyst Says | Actual (Source-Verified) |
|-------|--------------------|--------------------|-------------------------|
| **Submit URL path** | iac-ci posts to `engine_api_url` directly, may need `/init` appended (Gap 7.2) | Engine route is `POST /init` | **Both correct.** iac-ci does NOT append `/init`. Whether this works depends on whether `engine_api_url` in the settings table includes `/init` or not. Ambiguous. |
| **Engine response fields** | iac-ci expects `run_id`, `trace_id`, `done_bucket`, `done_key` | Engine returns `run_id`, `trace_id`, `flow_id`, `done_endpt`, `pr_search_tag`, `init_pr_comment` | **CONFLICT FOUND.** Engine returns `done_endpt` (a URI string), NOT `done_bucket` and `done_key` as separate fields. Neither analyst explicitly flagged this mismatch. |
| **order_events table name** | Hardcoded as `"order_events"` in iac-ci code | Engine Terraform creates `"iac-ci-order-events"` | **CONFLICT FOUND.** iac-ci uses `"order_events"` as default; engine creates `"iac-ci-order-events"`. These do not match. |
| **order_events PK name** | iac-ci queries on `trace_id` as hash key | Engine Terraform defines `hash_key = "pk"`, but Python uses `trace_id` | **Engine-side bug confirmed by engine analyst (12.2).** This also affects iac-ci because iac-ci queries on `trace_id` -- if the table is deployed with `pk` as hash key, iac-ci's queries will also fail. |
| **HMAC validation** | iac-ci sends `X-Hub-Signature-256` header | Engine does NOT validate any HMAC signature | **Both correct.** iac-ci sends it; engine ignores it. No immediate failure, but security gap. |
| **DynamoDB table name in iac-ci** | Hardcoded default `"order_events"` | Engine table named `"iac-ci-order-events"` | **iac-ci analyst identified hardcoding (Gap 7.3) but did NOT compare the default name against the engine's actual table name.** |
| **event_type field lookup** | Not explicitly analyzed | engine writes `event_type` field to DynamoDB | **CONFLICT FOUND.** iac-ci's `extract_event_by_type()` at `/home/gary/project/repos/temp/iac-ci/src/render/event_reader.py` line 32 checks `ev.get("type")`, but the engine writes the field as `event_type`. This means iac-ci will never find any event by type, breaking all formatters. |

### 1.3 Items Found Only During Source Verification

These issues were NOT identified by either analyst but were discovered through direct source-to-source comparison:

1. **`done_endpt` vs `done_bucket`/`done_key` response mismatch** -- Engine returns a single URI; iac-ci expects parsed components.
2. **`ev.get("type")` vs `event_type` field name mismatch** -- iac-ci render code will silently find no events.
3. **Table name mismatch: `"order_events"` vs `"iac-ci-order-events"`** -- Default table name in iac-ci does not match the engine's deployed table name.
4. **`pr_comment_search_tag` not sent by iac-ci** -- iac-ci's `JobPayload` does not include a `pr_comment_search_tag` field, so the engine will auto-generate one. This means the engine's initial PR comment uses a different search tag than iac-ci's final PR comment, preventing iac-ci from cleaning up the engine's comment.
5. **`job_timeout` defaults differ** -- iac-ci's `JobPayload` defaults to `1800` (30 min); engine's `Job` defaults to `3600` (60 min). Since iac-ci explicitly sets `job_timeout` from `GlobalSettings.job_timeout` (default 1800), the wire value will be 1800 and the engine will use it. No runtime conflict, but the documentation differs.

---

## 2. Explicit Contract Definitions

### A. Trigger Contract

**How does iac-ci invoke aws-execution-engine?**

| Aspect | iac-ci Side | Engine Side | Status |
|--------|-----------|-------------|--------|
| Protocol | HTTP POST via `requests` library | API Gateway HTTP API | Agreed |
| URL | `engine_api_url` from `iac-ci-settings` DynamoDB | API Gateway URL + `POST /init` route | See below |
| Body | `{"job_parameters_b64": "<base64>"}` | `_normalize_event()` extracts `job_parameters_b64` from API Gateway body | Agreed |
| Auth header | `X-Hub-Signature-256: sha256=<hmac>` | **Not validated** -- handler ignores all headers | Asymmetric |
| Content-Type | `application/json` | JSON parsed from `event.body` | Agreed |
| Timeout | 30 seconds client-side | Lambda has 300s timeout | Agreed (client more restrictive) |

**URL Path Issue:**

- **iac-ci source** (`/home/gary/project/repos/temp/iac-ci/src/submit/handler.py`, line 41-42): Posts to `engine_api_url` raw, no path appended.
- **Engine source** (`/home/gary/project/repos/temp/aws-execution-engine/infra/02-deploy/api_gateway.tf`): Route is `POST /init`.
- **Classification:** 🔄 **Conflicting** -- If `engine_api_url` is stored as `https://xxx.execute-api.region.amazonaws.com` (without `/init`), the request will hit a non-existent route and return 404. If stored as `https://xxx.execute-api.region.amazonaws.com/init`, it works.
- There is no validation or documentation of the expected format in `register_repo.sh`.

**HMAC Authentication:**

- **iac-ci source** (`/home/gary/project/repos/temp/iac-ci/src/submit/handler.py`, lines 34-38): Computes HMAC-SHA256 of the base64 payload using `engine_webhook_secret`.
- **Engine source** (`/home/gary/project/repos/temp/aws-execution-engine/src/init_job/handler.py`, lines 149-181): `handler()` calls `_normalize_event()` which parses the body but does NOT check any signature.
- **Classification:** ⚠️ **Designed but not implemented on engine side.** iac-ci sends the signature; engine ignores it. No functional failure, but a security gap.

---

### B. Input Contract (Job Payload)

**What iac-ci sends (via `JobPayload.to_dict()`):**

Source: `/home/gary/project/repos/temp/iac-ci/src/common/models.py`, lines 131-167.

**What engine receives (via `Job.from_dict()` -> `Job.from_b64()`):**

Source: `/home/gary/project/repos/temp/aws-execution-engine/src/common/models.py`, lines 82-96.

#### Job-Level Fields

| Field | iac-ci Sends | Engine Expects | Status |
|-------|-------------|---------------|--------|
| `git_repo` | Yes (required) | Yes (required) | ✅ |
| `pr_number` | Conditional (if PR) | Optional | ✅ |
| `issue_number` | Conditional (if issue) | Optional | ✅ |
| `git_token_location` | Yes (from `ssm_iac_ci_github_token` via settings) | Yes (required) | ✅ |
| `username` | Yes (from webhook) | Yes (required) | ✅ |
| `flow_label` | Yes (set to action name: "plan", "apply", etc.) | Optional, default "exec" | ✅ |
| `job_timeout` | Yes (from `GlobalSettings.job_timeout`, default 1800) | Optional, default 3600 | ✅ (iac-ci overrides engine default) |
| `git_ssh_key_location` | **Not sent** | Optional | ⚠️ (iac-ci uses `ssm_ssh_key` in settings but does not include it in payload) |
| `pr_comment_search_tag` | **Not sent** | Optional (auto-generated if missing) | 🔄 See PR Comment Contract |
| `presign_expiry` | **Not sent** | Optional, default 7200 | ✅ (engine uses default) |
| `commit_hash` | **Not sent at job level** | Optional | ⚠️ (iac-ci does not pin commit hash in payload) |

#### Per-Order Fields

| Field | iac-ci Sends | Engine Expects | Status |
|-------|-------------|---------------|--------|
| `order_name` | Yes (e.g., `"plan-terraform/vpc"`) | Optional (derived if missing) | ✅ |
| `cmds` | Yes (list of shell commands) | Yes (required) | ✅ |
| `timeout` | Yes (from `FolderConfig.timeout`) | Yes (required, positive int) | ✅ |
| `git_folder` | Yes (folder path) | Optional | ✅ |
| `use_lambda` | **Yes (boolean)** | **Backward compat: maps to `execution_target`** | 🔄 See details |
| `execution_target` | **Not sent** | Preferred field (default: "codebuild") | 🔄 See details |
| `must_succeed` | Yes (always `True`) | Optional (default `True`) | ✅ |
| `queue_id` | Yes (e.g., `"plan-terraform-vpc"`) | Optional | ✅ |
| `dependencies` | Yes (chained list) | Optional | ✅ |
| `env_vars` | Conditional (if set) | Optional | ✅ |
| `ssm_paths` | Conditional (if set) | Optional | ✅ |
| `secret_manager_paths` | Conditional (if set) | Optional | ✅ |
| `s3_location` | **Never sent** (iac-ci always uses git) | Optional | ✅ (not needed) |
| `git_repo` | **Not sent per-order** | Optional (inherits from job) | ✅ (engine inherits) |
| `sops_key` | **Not sent** | Optional (auto-generated) | ✅ |
| `commit_hash` | **Not sent per-order** | Optional | ⚠️ |
| `callback_url` | **Not sent** (engine generates) | Auto-generated | ✅ |
| `ssm_targets` | **Not sent** (iac-ci does not use SSM exec) | Required for SSM execution | ✅ (not applicable) |

#### `use_lambda` / `execution_target` Mismatch Detail

- **iac-ci sends** (`/home/gary/project/repos/temp/iac-ci/src/common/models.py`, line 151): `"use_lambda": True` or `"use_lambda": False`
- **Engine receives** (`/home/gary/project/repos/temp/aws-execution-engine/src/common/models.py`, lines 53-56):
  ```python
  # Backward compat: translate legacy use_lambda to execution_target
  if "use_lambda" in data and "execution_target" not in data:
      filtered["execution_target"] = "lambda" if data["use_lambda"] else "codebuild"
  filtered.pop("use_lambda", None)
  ```
- **Classification:** 🔄 **Functionally working due to backward compatibility, but technically misaligned.** The engine's `Order.from_dict()` handles the translation. However:
  - `use_lambda=True` -> `execution_target="lambda"` (correct for plan/drift/report)
  - `use_lambda=False` -> `execution_target="codebuild"` (correct for apply/destroy)
  - Engine validation (`validate.py` line 28) checks `order.execution_target in EXECUTION_TARGETS` AFTER `from_dict()` mapping, so this works.

- **Risk:** If the engine ever removes backward compatibility, iac-ci will break. This should be migrated.

---

### C. Output Contract (Init Response)

**What engine returns:**

Source: `/home/gary/project/repos/temp/aws-execution-engine/src/init_job/handler.py`, lines 129-137 and 140-146.

When called via API Gateway, the engine wraps the response in `_apigw_response()`:
```python
return {
    "statusCode": 200,
    "headers": {"Content-Type": "application/json"},
    "body": json.dumps({
        "status": "ok",
        "run_id": run_id,             # UUID string
        "trace_id": trace_id,         # 8-char hex string
        "flow_id": flow_id,           # "username:trace_id-flow_label"
        "done_endpt": done_endpt,     # "s3://iac-ci-done-xxxxx/run_id/done"
        "pr_search_tag": search_tag,  # random hex or provided
        "init_pr_comment": comment_id # int or None
    })
}
```

**What iac-ci expects:**

Source: `/home/gary/project/repos/temp/iac-ci/src/submit/handler.py`, lines 61-74.

```python
result = resp.json()
# ... extracts:
"run_id": result.get("run_id"),
"trace_id": result.get("trace_id"),
"done_bucket": result.get("done_bucket", ""),   # <-- DOES NOT EXIST IN ENGINE RESPONSE
"done_key": result.get("done_key", ""),          # <-- DOES NOT EXIST IN ENGINE RESPONSE
```

#### Field-by-Field Match

| Field | Engine Returns | iac-ci Expects | Status |
|-------|--------------|----------------|--------|
| `status` | `"ok"` or `"error"` | Not checked (only checks HTTP 200) | ⚠️ |
| `run_id` | UUID string | `result.get("run_id")` | ✅ |
| `trace_id` | 8-char hex | `result.get("trace_id")` | ✅ |
| `flow_id` | `"user:trace-label"` | **Not extracted** | ⚠️ (unused by iac-ci) |
| `done_endpt` | `"s3://bucket/run_id/done"` | **Not extracted** | 🔄 **CRITICAL** |
| `done_bucket` | **Not returned** | `result.get("done_bucket", "")` | 🔄 **CRITICAL** |
| `done_key` | **Not returned** | `result.get("done_key", "")` | 🔄 **CRITICAL** |
| `pr_search_tag` | Random hex | **Not extracted** | ⚠️ (needed for PR comment coordination) |
| `init_pr_comment` | Comment ID or None | **Not extracted** | ⚠️ (informational) |

**CRITICAL MISMATCH:** The engine returns `done_endpt` as a single S3 URI string (e.g., `s3://iac-ci-done-abcde/uuid/done`). iac-ci expects `done_bucket` and `done_key` as separate fields. Since neither field exists in the engine response, both will default to `""`, and the poll handler will never find the done marker. **This is a complete integration failure.**

---

### D. Done Endpoint Contract

**Where does engine write the done marker?**

Source: `/home/gary/project/repos/temp/aws-execution-engine/src/common/s3.py`, lines 95-107.

```python
def write_done_endpoint(bucket, run_id, status, summary, s3_client=None):
    key = f"{run_id}/done"
    payload = json.dumps({"status": status, "summary": summary})
    client.put_object(Bucket=bucket, Key=key, Body=payload)
```

- Bucket: `IAC_CI_DONE_BUCKET` env var (Terraform: `iac-ci-done-<hash>`)
- Key: `<run_id>/done`
- Content: `{"status": "succeeded|failed|timed_out", "summary": {"succeeded": N, "failed": N, "timed_out": N}}`

**How does iac-ci poll for it?**

Source: `/home/gary/project/repos/temp/iac-ci/src/poll/handler.py`, lines 30-44.

```python
done_bucket = event.get("done_bucket", "")
done_key = event.get("done_key", "")
# ...
if done_bucket and done_key:
    done_data = get_json(done_bucket, done_key)
```

Source: `/home/gary/project/repos/temp/iac-ci/src/common/s3.py`, lines 27-36. Uses `s3.get_object()`.

| Aspect | Engine Side | iac-ci Side | Status |
|--------|-----------|-------------|--------|
| Bucket name | `IAC_CI_DONE_BUCKET` (e.g., `iac-ci-done-abcde`) | From `event["done_bucket"]` (from submit response) | 🔄 (submit response does not provide this) |
| Key format | `<run_id>/done` | From `event["done_key"]` (from submit response) | 🔄 (submit response does not provide this) |
| Content format | `{"status": "...", "summary": {...}}` | Reads JSON, extracts `status` and `summary` | ✅ (format agreed) |
| Lifecycle | 1-day expiration on done bucket | Poll happens within minutes/hours of submission | ✅ |

**Net assessment:** 🔄 **CRITICAL** -- The done marker format is agreed, but the mechanism to communicate the bucket and key from engine to iac-ci is broken (see Output Contract section C).

---

### E. Event/Order Data Contract

**How does iac-ci read order_events from the engine's DynamoDB table?**

#### Table Name

| Aspect | iac-ci Side | Engine Side | Status |
|--------|-----------|-------------|--------|
| Default table name in code | `"order_events"` (`/home/gary/project/repos/temp/iac-ci/src/common/dynamo.py`, line 123) | `"iac-ci-order-events"` (`/home/gary/project/repos/temp/aws-execution-engine/infra/02-deploy/dynamodb.tf`, line 18) | 🔄 **Names do not match** |
| Environment variable | None -- hardcoded default | `IAC_CI_ORDER_EVENTS_TABLE` (engine reads from env) | 🔄 |
| Render handler | Calls `read_events(trace_id)` without passing table_name | N/A | 🔄 |

**CRITICAL MISMATCH:** iac-ci defaults to table name `"order_events"` but the engine's Terraform creates `"iac-ci-order-events"`. iac-ci will query a non-existent table.

#### Key Schema

| Aspect | iac-ci Side | Engine Side (Code) | Engine Side (Terraform) | Status |
|--------|-----------|-------------------|------------------------|--------|
| Hash key name | `trace_id` (used in `Key("trace_id").eq()`) | `trace_id` (used in `Key("trace_id").eq()`) | `pk` (`hash_key = "pk"`) | 🔄 **Terraform vs code mismatch** |
| Sort key name | `sk` (extracted from results) | `sk` (written as `f"{order_name}:{epoch}"`) | `sk` | ✅ |
| GSI | Not used by iac-ci | GSI on `order_name` + `epoch` | Defined in Terraform | ✅ (not relevant) |

**CRITICAL:** The engine's Terraform defines `hash_key = "pk"` but all Python code (both engine's `dynamodb.py` and iac-ci's `dynamo.py`) queries on `trace_id` as the hash key. If deployed from Terraform, the table will have `pk` as the partition key, and all queries keying on `trace_id` will fail with `ValidationException`.

#### Event Fields

Engine writes events via `put_event()` (`/home/gary/project/repos/temp/aws-execution-engine/src/common/dynamodb.py`, lines 143-166):

```python
item = {
    "trace_id": trace_id,
    "sk": f"{order_name}:{epoch}",
    "order_name": order_name,
    "epoch": epoch,
    "event_type": event_type,     # <-- field name
    "status": status,
}
if extra_fields:
    item.update(extra_fields)
```

iac-ci reads events via `extract_event_by_type()` (`/home/gary/project/repos/temp/iac-ci/src/render/event_reader.py`, line 32):

```python
if ev.get("type") == event_type:   # <-- looks for "type", NOT "event_type"
```

| Event Field | Engine Writes | iac-ci Reads | Status |
|-------------|-------------|-------------|--------|
| Event type identifier | `event_type` | `ev.get("type")` | 🔄 **CRITICAL field name mismatch** |
| Status | `status` | `ev.get("status")` | ✅ |
| Order name | `order_name` | extracted from SK via `rsplit(":", 1)[0]` | ✅ |
| Extra data fields | Flattened into item via `extra_fields` | Accessed via `ev.get("data", {})` in formatters | ⚠️ (depends on how subprocess events structure their data) |

**CRITICAL MISMATCH:** The engine stores the event type in a field called `event_type`. iac-ci's `extract_event_by_type()` looks up `ev.get("type")`, which will always return `None`. As a result, every formatter lookup will fail, and iac-ci will render empty PR comments with no plan/validate/fmt/tfsec/infracost data.

---

### F. Credential Contract

**How do AWS credentials flow?**

| Step | Owner | Mechanism | Status |
|------|-------|-----------|--------|
| 1. iac-ci stores GitHub token SSM path | iac-ci | `ssm_iac_ci_github_token` in `iac-ci-settings` | ✅ |
| 2. iac-ci sends `git_token_location` in payload | iac-ci | `git_token_location` field (format: `aws:::ssm:<path>`) | ✅ |
| 3. Engine fetches token from SSM during repackage | Engine | `fetch_ssm_values()` in `code_source.py` | ✅ |
| 4. Engine clones repo using fetched token | Engine | `clone_repo()` with `x-access-token:{token}@github.com` | ✅ |
| 5. Engine encrypts all env vars into SOPS bundle | Engine | `OrderBundler.repackage()` | ✅ (but see SOPS key gap) |
| 6. Worker decrypts SOPS and executes commands | Engine | `_decrypt_and_load_env()` in `worker/run.py` | ❌ (SOPS key not persisted) |

**SOPS Key Issue (engine-internal, but impacts iac-ci indirectly):**

The age private key is generated in `init_job` Lambda memory and never persisted. Workers cannot decrypt the SOPS bundle. This means ALL orders routed through `POST /init` will fail at the worker step. This is documented in the engine analyst's report (12.1) with a fix plan in `TODO/sops-key-ssm-storage.md`.

**SSM Paths:**

- iac-ci sends `ssm_paths` per-order (for target account credentials)
- Engine fetches these during repackage via `fetch_ssm_values()`
- The paths are arbitrary strings controlled by the iac-ci payload
- No SSM path format validation exists on either side

**Classification:** ✅ Credential flow design is agreed. ❌ SOPS key persistence is not implemented (engine-side blocker).

---

### G. Error Contract

**How are failures communicated across the boundary?**

#### Init-Time Errors (Engine -> iac-ci)

Source: `/home/gary/project/repos/temp/aws-execution-engine/src/init_job/handler.py`, lines 140-181.

| Scenario | Engine Returns | iac-ci Handles | Status |
|----------|--------------|----------------|--------|
| HTTP 200, `status: "ok"` | `{status: "ok", run_id, trace_id, ...}` | Extracts `run_id`, `trace_id` | ✅ |
| HTTP 400, validation error | `{status: "error", errors: [...], run_id, trace_id}` | Logs error, returns `submit_error` | ⚠️ (does not extract `errors` list) |
| HTTP 400, missing payload | `{status: "error", error: "Missing job_parameters_b64"}` | Logs error, returns `submit_error` | ⚠️ |
| HTTP 405, wrong method | `{status: "error", error: "Method X not allowed"}` | Logs error, returns `submit_error` | ⚠️ |
| HTTP 500, exception | `{status: "error", error: "<exception message>"}` | Logs error, returns `submit_error` | ⚠️ |

**iac-ci error handling** (`/home/gary/project/repos/temp/iac-ci/src/submit/handler.py`, lines 51-59):
```python
if resp.status_code != 200:
    return {
        **event,
        "submit_error": f"Engine returned {resp.status_code}: {resp.text[:200]}",
    }
```

The Step Function does NOT have an explicit error handler for `submit_error`. The `SubmitToEngine` state transitions to `PollForDone` regardless. If submission failed, `done_bucket` and `done_key` will be empty strings, and the poll loop will spin until `job_timeout` is reached, then transition to `RenderTimeout`.

**Classification:** ⚠️ iac-ci handles errors by passing them through but has no short-circuit to avoid pointless polling after submission failure.

#### Runtime Errors (via Done Endpoint)

| Status | Engine Writes | iac-ci Reads | Status |
|--------|-------------|-------------|--------|
| `"succeeded"` | All orders succeeded | `done_status: "succeeded"` -> RenderPR | ✅ |
| `"failed"` | At least one `must_succeed` order failed | `done_status: "failed"` -> RenderPR | ✅ |
| `"timed_out"` | At least one order timed out | `done_status: "timed_out"` -> RenderPR | ✅ |

The done endpoint `summary` field counts are also agreed:
```json
{"succeeded": N, "failed": N, "timed_out": N}
```

**Classification:** ✅ Format agreed (contingent on the done endpoint being reachable -- see Contract D).

---

### H. Timeout Contract

**How do timeouts work across the boundary?**

| Timeout Type | Who Sets | Value | Who Detects | Status |
|-------------|---------|-------|-------------|--------|
| Per-order timeout | iac-ci (from `FolderConfig.timeout`, default 300s) | Sent in `order.timeout` | Engine watchdog Step Function (polls every 60s) | ✅ |
| Job timeout | iac-ci (from `GlobalSettings.job_timeout`, default 1800s) | Sent in `job_timeout` field; also used in iac-ci's poll loop | Both sides | ✅ |
| iac-ci poll timeout | iac-ci Step Function | `job_timeout` in event, checked in `poll/handler.py` | iac-ci's `PollForDone` Lambda | ✅ |
| Client HTTP timeout | iac-ci submit handler | 30 seconds | `requests` library | ✅ |

**Timeout Interaction:**

1. **iac-ci poll timeout** (`/home/gary/project/repos/temp/iac-ci/src/poll/handler.py`, lines 47-48): Elapsed time since first poll exceeds `job_timeout` -> `timed_out: True` -> Step Function goes to `RenderTimeout`.
2. **Engine per-order watchdog** (`/home/gary/project/repos/temp/aws-execution-engine/src/watchdog_check/handler.py`): Each order gets its own Step Function execution that polls every 60s. If `current_time > start_time + order.timeout`, writes a `timed_out` result.json.
3. **Engine job finalization**: When all orders are terminal (including timed_out), writes done endpoint.

**Potential Race:** If iac-ci's `job_timeout` is shorter than the sum of all order timeouts, iac-ci may declare a timeout and render a timeout comment before the engine has finalized. The engine will still write the done endpoint eventually, but iac-ci won't poll for it.

**Classification:** ✅ Timeouts are agreed in design. ⚠️ The race condition between iac-ci poll timeout and engine finalization is not addressed.

---

### I. PR Comment Contract

**Both systems post PR comments. How do they coordinate?**

#### Engine's PR Comment

Source: `/home/gary/project/repos/temp/aws-execution-engine/src/init_job/pr_comment.py`.

- **When:** During `init_job`, after orders are inserted.
- **Tag format:** `###<search_tag>### #<run_id> #<flow_id>` (last line of comment body).
- **Search tag source:** `job.pr_comment_search_tag` or auto-generated `secrets.token_hex(4)`.
- **Comment content:** "Order Summary" with order names and "queued" status.
- **Token:** `getattr(job, "_git_token", "")` -- fragile private attribute.

#### iac-ci's PR Comment

Source: `/home/gary/project/repos/temp/iac-ci/src/render/handler.py`.

- **When:** After done endpoint is detected (all orders complete).
- **Tag format:** `iac-ci:::tag::{md5_hash}` where hash = `md5(repo_name + pr_number)` (appended to last line).
- **Comment content:** Formatted plan/validate/fmt/tfsec/infracost output per order.
- **Token:** Fetched from SSM via `get_github_token(settings["ssm_iac_ci_github_token"])`.

#### Search Tag Mismatch

| Aspect | Engine | iac-ci | Status |
|--------|--------|--------|--------|
| Tag format | `###<hex>###` with VcsHelper block format | `iac-ci:::tag::{md5}` | 🔄 **Incompatible formats** |
| Tag source | `pr_comment_search_tag` from payload (or random) | Deterministic from `repo_name + pr_number` | 🔄 |
| Lookup method | Last-line regex match `###...###` | Substring search in body `tag in comment.body` | 🔄 |

**iac-ci does NOT send `pr_comment_search_tag` in the payload.** The iac-ci `JobPayload.to_dict()` method (`/home/gary/project/repos/temp/iac-ci/src/common/models.py`, lines 131-167) does not include this field. Therefore, the engine auto-generates a random search tag for its initial comment.

**Result:** The engine posts an initial "Order Summary" comment with a random tag (`###random_hex###`). iac-ci later posts a final results comment with its own deterministic tag (`iac-ci:::tag::{md5}`). Neither system can find or clean up the other's comments. The PR will have TWO comments from the bot for every run: one initial summary (never updated or deleted) and one final result.

#### Cleanup

- iac-ci cleans up its own status-tagged comments via `cleanup_comments()` before posting the final result.
- Engine does NOT update or clean up its initial PR comment after finalization (confirmed in engine analyst report 12.8).
- Neither system cleans up the other's comments.

**Classification:** 🔄 **PR comments are uncoordinated.** The engine's initial comment will orphan on every run.

---

## 3. Classification Summary Table

| # | Contract Point | Status | Severity | Notes |
|---|---------------|--------|----------|-------|
| A.1 | HTTP POST to engine API | ✅ | -- | Protocol agreed |
| A.2 | URL path (`/init` suffix) | 🔄 | HIGH | Depends on how `engine_api_url` is stored |
| A.3 | HMAC authentication | ⚠️ | HIGH | iac-ci sends; engine ignores |
| A.4 | Request body format | ✅ | -- | `{"job_parameters_b64": "..."}` agreed |
| B.1 | Job-level fields | ✅ | -- | All required fields present |
| B.2 | `use_lambda` vs `execution_target` | 🔄 | MEDIUM | Works via backward compat, should migrate |
| B.3 | `pr_comment_search_tag` not sent | 🔄 | MEDIUM | Causes orphan engine PR comments |
| B.4 | `commit_hash` not sent | ⚠️ | LOW | Engine clones HEAD; no pinning |
| C.1 | `run_id` in response | ✅ | -- | Agreed |
| C.2 | `trace_id` in response | ✅ | -- | Agreed |
| C.3 | `done_bucket` / `done_key` vs `done_endpt` | 🔄 | **CRITICAL** | iac-ci expects split fields; engine returns URI |
| D.1 | Done file path format | ✅ | -- | `<run_id>/done` agreed |
| D.2 | Done file content format | ✅ | -- | `{status, summary}` agreed |
| D.3 | Done bucket name propagation | 🔄 | **CRITICAL** | Blocked by C.3 |
| E.1 | order_events table name | 🔄 | **CRITICAL** | `"order_events"` vs `"iac-ci-order-events"` |
| E.2 | order_events hash key (Terraform) | 🔄 | **CRITICAL** | Terraform: `pk`; Code: `trace_id` |
| E.3 | `event_type` vs `type` field name | 🔄 | **CRITICAL** | Engine writes `event_type`; iac-ci reads `type` |
| E.4 | Event data structure (extra_fields) | ⚠️ | MEDIUM | Depends on subprocess event format |
| F.1 | `git_token_location` format | ✅ | -- | `aws:::ssm:<path>` agreed |
| F.2 | SOPS key persistence | ❌ | **CRITICAL** | Engine-internal: key lost after init_job |
| G.1 | HTTP error codes | ⚠️ | MEDIUM | iac-ci logs but does not short-circuit |
| G.2 | Done endpoint status values | ✅ | -- | `succeeded/failed/timed_out` agreed |
| H.1 | Per-order timeout | ✅ | -- | Agreed |
| H.2 | Job-level timeout | ✅ | -- | Agreed (iac-ci overrides engine default) |
| H.3 | Poll timeout vs engine finalize race | ⚠️ | LOW | Not addressed |
| I.1 | PR comment search tag format | 🔄 | MEDIUM | Incompatible formats between systems |
| I.2 | PR comment orphaning | 🔄 | MEDIUM | Engine comment never cleaned up |
| I.3 | Dual-bot-comment per run | 🔄 | MEDIUM | Two bot comments per execution |

**Summary:**
- ✅ Implemented and agreed: 12 items
- ⚠️ Designed but incomplete: 8 items
- 🔄 Conflicting: 11 items
- ❌ Not defined: 1 item

---

## 4. Conflict Details

### Conflict 4.1: `done_endpt` vs `done_bucket`/`done_key` (C.3)

**What iac-ci expects:**

File: `/home/gary/project/repos/temp/iac-ci/src/submit/handler.py`, lines 72-73
```python
"done_bucket": result.get("done_bucket", ""),
"done_key": result.get("done_key", ""),
```

**What engine provides:**

File: `/home/gary/project/repos/temp/aws-execution-engine/src/init_job/handler.py`, line 134
```python
"done_endpt": done_endpt,  # "s3://iac-ci-done-abcde/<run_id>/done"
```

**Proposed resolution:** **Change iac-ci** to parse `done_endpt` URI into bucket and key:
```python
done_endpt = result.get("done_endpt", "")
if done_endpt.startswith("s3://"):
    parts = done_endpt[5:].split("/", 1)
    done_bucket = parts[0]
    done_key = parts[1] if len(parts) > 1 else ""
```

**Alternatively**, change the engine to return `done_bucket` and `done_key` as separate fields. But since the engine is designed to be generic and `done_endpt` is its standard response, it is better to change iac-ci.

**Which side should change:** iac-ci (`submit/handler.py`).

---

### Conflict 4.2: order_events Table Name (E.1)

**What iac-ci expects:**

File: `/home/gary/project/repos/temp/iac-ci/src/common/dynamo.py`, line 123
```python
def get_order_events(trace_id: str, table_name: str = "order_events"):
```

**What engine deploys:**

File: `/home/gary/project/repos/temp/aws-execution-engine/infra/02-deploy/dynamodb.tf`, line 18
```hcl
resource "aws_dynamodb_table" "order_events" {
  name = "iac-ci-order-events"
```

**Proposed resolution:** **Change iac-ci** to:
1. Accept `ORDER_EVENTS_TABLE_NAME` as a Lambda environment variable.
2. Pass the engine's actual table name (`iac-ci-order-events`) via Terraform.
3. Fall back to the environment variable in `get_order_events()` and `read_events()`.

**Which side should change:** iac-ci (code + Terraform).

---

### Conflict 4.3: order_events Hash Key Name (E.2)

**What both iac-ci and engine code expect:**

Both query using `Key("trace_id").eq(trace_id)`.

**What engine Terraform deploys:**

File: `/home/gary/project/repos/temp/aws-execution-engine/infra/02-deploy/dynamodb.tf`, lines 19-20
```hcl
hash_key  = "pk"
range_key = "sk"
```

**Proposed resolution:** **Change engine Terraform** to use `trace_id` as the hash key:
```hcl
hash_key  = "trace_id"
range_key = "sk"
```
And update the attribute definition accordingly.

**Which side should change:** Engine (Terraform only -- code already correct).

---

### Conflict 4.4: `event_type` vs `type` Field Name (E.3)

**What engine writes:**

File: `/home/gary/project/repos/temp/aws-execution-engine/src/common/dynamodb.py`, line 161
```python
"event_type": event_type,
```

**What iac-ci reads:**

File: `/home/gary/project/repos/temp/iac-ci/src/render/event_reader.py`, line 32
```python
if ev.get("type") == event_type:
```

**Proposed resolution:** **Change iac-ci** to use `event_type` instead of `type`:
```python
if ev.get("event_type") == event_type:
```

**Which side should change:** iac-ci (`event_reader.py`).

---

### Conflict 4.5: `use_lambda` vs `execution_target` (B.2)

**What iac-ci sends:**

File: `/home/gary/project/repos/temp/iac-ci/src/common/models.py`, line 151
```python
od["use_lambda"] = order.use_lambda  # boolean
```

**What engine expects:**

File: `/home/gary/project/repos/temp/aws-execution-engine/src/common/models.py`, line 39
```python
execution_target: str = "codebuild"  # "lambda", "codebuild", or "ssm"
```

**Current state:** Engine has backward compatibility mapping in `Order.from_dict()` (line 53-56). This works today.

**Proposed resolution:** **Change iac-ci** to:
1. Replace `use_lambda: bool = True` with `execution_target: str = "lambda"` in the `Order` dataclass.
2. Update `cmd_resolver.py` to set `execution_target="codebuild"` for apply/destroy, `execution_target="lambda"` for plan/drift/report.
3. Update `to_dict()` to serialize `execution_target` instead of `use_lambda`.

**Which side should change:** iac-ci (models, cmd_resolver, job_builder).

---

### Conflict 4.6: URL Path for `/init` (A.2)

**What iac-ci does:**

File: `/home/gary/project/repos/temp/iac-ci/src/submit/handler.py`, line 41
```python
resp = requests.post(engine_api_url, ...)
```

**What engine expects:**

Route: `POST /init` on API Gateway.

**Proposed resolution:** **Change iac-ci** to append `/init`:
```python
url = engine_api_url.rstrip("/") + "/init"
resp = requests.post(url, ...)
```

Alternatively, document in `register_repo.sh` that `engine_api_url` must include the `/init` path. But appending in code is more robust.

**Which side should change:** iac-ci (`submit/handler.py`).

---

### Conflict 4.7: PR Comment Search Tag Coordination (I.1, I.2, I.3)

**What engine uses:**

- Tag format: `###<search_str>### #<run_id> #<flow_id>` (VcsHelper format)
- Search tag: `pr_comment_search_tag` from payload or auto-generated hex
- Lookup: Last-line regex match

**What iac-ci uses:**

- Tag format: `iac-ci:::tag::{md5_hash}` (appended as text to comment body)
- Search tag: Deterministic `md5(repo_name + pr_number)`
- Lookup: Substring search in comment body

**Proposed resolution:** Two options:

**Option A (Recommended):** iac-ci sends `pr_comment_search_tag` in the payload, matching its own tag format, and the engine's cleanup step (if implemented) uses the same tag. This requires:
1. Add `pr_comment_search_tag` to iac-ci's `JobPayload` and `to_dict()`.
2. Set it to `generate_search_tag(repo_name, pr_number)` before submission.
3. Have iac-ci's `render/handler.py` clean up comments matching the engine's tag format too. OR have the engine not post PR comments when `pr_comment_search_tag` is provided (indicating the caller handles comments).

**Option B:** Disable engine PR comments entirely for iac-ci-sourced jobs (engine only posts for direct API callers). This requires a flag in the payload like `skip_pr_comment: true`.

**Which side should change:** Both (iac-ci adds tag to payload; engine either uses iac-ci's tag or adds skip option).

---

## 5. Integration Test Requirements

### 5.1 Contract Verification Tests

| Test ID | Contract Point | Test Description | Priority |
|---------|---------------|------------------|----------|
| INT-01 | A.2 | Submit handler constructs correct URL with `/init` path and gets HTTP 200 | P0 |
| INT-02 | B.1 | `JobPayload.to_dict()` output passes engine's `validate_orders()` | P0 |
| INT-03 | B.2 | `use_lambda=True` in payload maps to `execution_target="lambda"` in engine `Order.from_dict()` | P0 |
| INT-04 | B.2 | `use_lambda=False` in payload maps to `execution_target="codebuild"` in engine `Order.from_dict()` | P0 |
| INT-05 | C.3 | Submit handler correctly parses `done_endpt` URI into `done_bucket` + `done_key` | P0 |
| INT-06 | D.1 | Poll handler finds done marker at `<done_bucket>/<run_id>/done` | P0 |
| INT-07 | D.2 | Poll handler correctly parses `{status, summary}` from done file | P0 |
| INT-08 | E.1 | Render handler queries correct table name (`iac-ci-order-events`) | P0 |
| INT-09 | E.2 | iac-ci's `get_order_events()` can query engine's table using `trace_id` as hash key | P0 |
| INT-10 | E.3 | `extract_event_by_type()` matches events using `event_type` field name | P0 |
| INT-11 | G.1 | Submit handler handles engine HTTP 400/500 responses gracefully | P1 |
| INT-12 | G.2 | Submit failure does not cause infinite poll loop | P1 |
| INT-13 | H.1 | Per-order timeout in payload is respected by engine watchdog | P1 |
| INT-14 | I.1 | Engine's initial PR comment is cleaned up by iac-ci's final comment | P1 |
| INT-15 | A.3 | Engine validates HMAC signature (after implementation) | P2 |

### 5.2 End-to-End Flow Tests

| Test ID | Flow | Description | Priority |
|---------|------|-------------|----------|
| E2E-01 | Plan | `plan iac-ci folder` -> webhook -> stepf -> package -> submit -> engine init -> orchestrate -> worker -> callback -> done -> poll -> render | P0 |
| E2E-02 | Apply | `apply iac-ci folder` -> confirm -> submit -> engine -> codebuild -> done -> render | P1 |
| E2E-03 | Multi-folder | Plan with 3 folders, chained dependencies, all succeed | P1 |
| E2E-04 | Failure | Plan where one order fails, verify done status is "failed" | P1 |
| E2E-05 | Timeout | Order exceeds timeout, watchdog writes timed_out, verify iac-ci renders timeout | P1 |

---

## 6. Dependency Diagram

What must be built/fixed first, in order, before end-to-end works:

### Phase 0: Engine-Internal Blockers (No iac-ci changes needed)

```
1. Fix order_events table Terraform: hash_key = "trace_id" (not "pk")
   File: /home/gary/project/repos/temp/aws-execution-engine/infra/02-deploy/dynamodb.tf, line 20
   Blocker for: ALL event reads (both engine and iac-ci)

2. Fix get_all_orders() IAM: add dynamodb:Scan OR add GSI + use Query
   File: /home/gary/project/repos/temp/aws-execution-engine/infra/02-deploy/iam.tf (orchestrator policy)
   File: /home/gary/project/repos/temp/aws-execution-engine/src/common/dynamodb.py, line 102
   Blocker for: Orchestrator reading order state

3. Implement SOPS key persistence (SSM storage)
   File: /home/gary/project/repos/temp/aws-execution-engine/src/common/sops.py
   File: /home/gary/project/repos/temp/aws-execution-engine/src/worker/run.py
   Blocker for: ALL worker execution via init_job path
```

### Phase 1: Critical Cross-System Fixes (iac-ci changes)

```
4. Fix done_endpt parsing in submit handler (Conflict 4.1)
   File: /home/gary/project/repos/temp/iac-ci/src/submit/handler.py, lines 72-73
   Depends on: Nothing
   Blocker for: Poll handler finding done marker

5. Fix event_type field name in event_reader (Conflict 4.4)
   File: /home/gary/project/repos/temp/iac-ci/src/render/event_reader.py, line 32
   Depends on: Nothing
   Blocker for: PR comment rendering with any content

6. Fix order_events table name (Conflict 4.2)
   File: /home/gary/project/repos/temp/iac-ci/src/common/dynamo.py, line 123
   File: /home/gary/project/repos/temp/iac-ci/src/render/event_reader.py, line 10
   File: /home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/lambdas.tf (add env var)
   Depends on: Engine deploys table first
   Blocker for: iac-ci reading any events

7. Append /init to submit URL (Conflict 4.6)
   File: /home/gary/project/repos/temp/iac-ci/src/submit/handler.py, line 41
   Depends on: Nothing
   Blocker for: Submit reaching engine
```

### Phase 2: Correctness Fixes

```
8. Migrate use_lambda to execution_target (Conflict 4.5)
   File: /home/gary/project/repos/temp/iac-ci/src/common/models.py (Order dataclass + to_dict)
   File: /home/gary/project/repos/temp/iac-ci/src/package/cmd_resolver.py (ResolvedOrder)
   File: /home/gary/project/repos/temp/iac-ci/src/package/job_builder.py (references)
   Depends on: Nothing (backward compat means this can happen anytime)
   Blocker for: Nothing (but removes fragile backward-compat dependency)

9. Configure IAM cross-account access for iac-ci
   File: /home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/variables.tf
   File: /home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/iam.tf
   Depends on: Engine deployed (need ARN values)
   Blocker for: iac-ci accessing engine's DynamoDB and S3

10. Add Lambda environment variables for table names and resource ARNs
    File: /home/gary/project/repos/temp/iac-ci/infra/deploy/modules/iac_ci/lambdas.tf
    Depends on: Items 6, 9
    Blocker for: Production deployment
```

### Phase 3: Quality & Security

```
11. Coordinate PR comment search tags (Conflict 4.7)
    Files: iac-ci models.py, submit handler; potentially engine pr_comment.py
    Depends on: Items 4-7 (basic integration working)
    Blocker for: Clean PR comments

12. Implement HMAC validation in engine
    File: /home/gary/project/repos/temp/aws-execution-engine/src/init_job/handler.py
    Depends on: Nothing
    Blocker for: Security (not function)

13. Add unit tests for submit, poll, confirmation modules in iac-ci
    Depends on: Items 4-7
    Blocker for: Confidence in integration
```

### Dependency Graph (Critical Path)

```
[Engine Phase 0]          [iac-ci Phase 1]
     |                         |
  1 (TF fix)               4 (done_endpt)
     |                     5 (event_type)
  2 (scan fix)             6 (table name)
     |                     7 (URL /init)
  3 (SOPS key)                |
     |                        |
     +--------+  +------------+
              |  |
         [Phase 2: Integration]
              |
         8 (execution_target)
         9 (IAM cross-access)
        10 (env vars)
              |
         [Phase 3: Quality]
              |
        11 (PR comments)
        12 (HMAC auth)
        13 (unit tests)
```

---

## 7. Open Questions

### Q1. What should `engine_api_url` contain?

Should the `engine_api_url` stored in `iac-ci-settings` DynamoDB include the `/init` path suffix or not?

**Options:**
- **(a)** Store full URL including path: `https://xxx.execute-api.region.amazonaws.com/init`
- **(b)** Store base URL only: `https://xxx.execute-api.region.amazonaws.com`; append `/init` in code

**Recommendation:** Option (b) -- more flexible. If a future endpoint is added (e.g., `/status`), we only change code, not every settings record.

**Decision needed from:** Project owner.

### Q2. Should the engine validate HMAC signatures?

iac-ci already sends the `X-Hub-Signature-256` header. The engine ignores it.

**Options:**
- **(a)** Implement HMAC validation in engine (shared secret stored in SSM or env var)
- **(b)** Remove HMAC from iac-ci and rely on network-level security (VPC, security groups, WAF)
- **(c)** Switch to IAM auth on API Gateway (SigV4)

**Recommendation:** Option (a) for iac-ci integration, with option (c) as a long-term goal.

**Decision needed from:** Security/architecture owner.

### Q3. Should the engine post PR comments for iac-ci-sourced jobs?

Currently both systems post separate PR comments with incompatible search tag formats, resulting in orphaned engine comments.

**Options:**
- **(a)** Engine posts initial comment, iac-ci cleans it up and posts final comment (requires coordinated tags)
- **(b)** iac-ci sends `skip_pr_comment: true` in payload; engine skips PR comment entirely
- **(c)** Engine updates its own comment to final state; iac-ci only reads events for rendering

**Recommendation:** Option (b) -- cleanest separation of concerns. iac-ci owns the PR comment lifecycle for IaC operations.

**Decision needed from:** Project owner.

### Q4. Should iac-ci pin commit_hash in the payload?

Currently, iac-ci does not send `commit_hash`. The engine clones the default branch HEAD. If the PR branch has new commits between iac-ci's clone (in `package/handler.py`) and the engine's clone (in `repackage.py`), the execution may use different code.

**Options:**
- **(a)** iac-ci passes `commit_hash` from `webhook_info.commit_hash` (already available from the webhook payload)
- **(b)** Leave as-is (acceptable for most cases; PR comments show which commit triggered it)

**Recommendation:** Option (a) -- low cost, high correctness.

**Decision needed from:** Project owner.

### Q5. How should the stale `iac-ci/engine/` directory be handled?

The engine has moved to a separate repo (`aws-execution-engine`). The `iac-ci/engine/` directory still exists with outdated docs (references `process_webhook` instead of `init_job`, uses `use_lambda` instead of `execution_target`, etc.).

**Options:**
- **(a)** Delete `iac-ci/engine/` entirely
- **(b)** Replace with a README pointing to the new repo
- **(c)** Keep as-is (risk of confusion)

**Recommendation:** Option (a) with a note in `iac-ci/CLAUDE.md`.

**Decision needed from:** Project owner.

### Q6. How should the order_events table schema mismatch be resolved?

The Terraform defines `hash_key = "pk"` but all code uses `trace_id` as the hash key.

**Options:**
- **(a)** Change Terraform to `hash_key = "trace_id"` (matches code, simplest fix)
- **(b)** Change code to use `pk` as the attribute name and store `trace_id` as the `pk` value (matches DynamoDB convention but requires code changes in both repos)

**Recommendation:** Option (a) -- less change, and `trace_id` is a meaningful name for the partition key.

**Decision needed from:** Engine maintainer.

### Q7. Should iac-ci add error short-circuit after submit failure?

Currently, if `SubmitToEngine` fails (non-200 response), the Step Function proceeds to `PollForDone` with empty `done_bucket`/`done_key`. The poll loop runs until `job_timeout`, then renders a timeout comment.

**Options:**
- **(a)** Add a `CheckSubmitSuccess` Choice state after `SubmitToEngine` that checks for `submit_error` and routes directly to a `RenderSubmitError` state
- **(b)** Have the `PollForDone` Lambda detect empty `done_bucket` and immediately return `timed_out: True`
- **(c)** Leave as-is (timeout comment is "good enough")

**Recommendation:** Option (a) -- faster feedback to user and clearer error messages.

**Decision needed from:** Project owner.

### Q8. What is the subprocess event file format contract?

iac-ci's formatters expect specific fields in events (e.g., `data.add`, `data.change`, `data.destroy` for `tf_plan`). These values come from subprocess event JSON files written by the commands themselves (e.g., a terraform plan wrapper script writes `tf_plan.json` to `$IAC_CI_EVENTS_DIR`).

Who defines the event file schema? Is it:
- **(a)** Defined by the commands themselves (each terraform wrapper knows its output format)
- **(b)** Defined by iac-ci's formatters (commands must conform)
- **(c)** Defined in a shared spec document

**Recommendation:** Option (c) -- create a shared spec that both the command wrappers and iac-ci formatters reference.

**Decision needed from:** Project owner.

---

*End of contract document. All file paths are absolute. All findings have been verified against source code.*
