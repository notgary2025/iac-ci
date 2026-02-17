# Architecture

## System Overview

aws-exec-engine is a generic, event-driven execution system. It receives jobs containing orders, queues them, and executes them via AWS Lambda or CodeBuild with dependency resolution, cross-account credential management, and VCS PR tracking.

The system is split into two flows:

- **Part 1 (init_job):** Receive, validate, package, and queue orders
- **Part 2 (execute_orders):** Orchestrate execution of queued orders

---

## Part 1: init_job (ProcessWebhook Lambda)

### Upstream

Commands are resolved before entering this system. For example, an IAC layer translates `tf_plan:::tofu:1.6` into concrete shell commands before triggering. By the time a job reaches init_job, every order has a concrete `cmds[]` list. This system does not know or care what the commands do.

### Trigger Sources

```mermaid
flowchart LR
    SNS["SNS"]
    DI["Direct Invoke"]
    SFN["Step Function"]
    URL["Lambda URL"]
    APIGW["API Gateway<br><i>POST /webhook</i><br>signature verification"]
    PW["process_webhook<br><i>cmds[] already resolved</i>"]

    SNS --> APIGW
    DI --> APIGW
    SFN --> APIGW
    URL --> APIGW
    APIGW --> PW

    style SNS fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style DI fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style SFN fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style URL fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style APIGW fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style PW fill:#3d1f00,stroke:#f97316,color:#e2e8f0
```

### Flow

```mermaid
flowchart TD
    INPUT["job_parameters_b64<br><i>trace_id, run_id, done_endpt</i>"]
    S1["Step 1: Generate Flow ID + Validate<br><i>check cmds[], timeout, code source</i>"]
    S2["Step 2: Repackage Each Order<br><i>fetch code, SSM/secrets, SOPS encrypt</i>"]
    S3["Step 3: Upload to S3<br><i>exec.zip per order</i>"]
    S4["Step 4: Insert to DynamoDB<br><i>orders table, status: queued</i>"]
    S5["Step 5: Init PR Comment<br><i>search tag + order summary</i>"]
    S6["Step 6: Kick Off Orchestrator<br><i>write init trigger to S3</i>"]
    RESP["Response<br><i>run_id, trace_id, flow_id, done_endpt</i>"]

    INPUT --> S1 --> S2 --> S3 --> S4 --> S5 --> S6 --> RESP

    style INPUT fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style S1 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style S2 fill:#3d1f00,stroke:#f97316,color:#e2e8f0
    style S3 fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style S4 fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style S5 fill:#003d2b,stroke:#10b981,color:#e2e8f0
    style S6 fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style RESP fill:#003d2b,stroke:#10b981,color:#e2e8f0
```

```
process_job_and_insert_orders()

inputs:
  - job_parameters_b64
  - trace_id (auto-gen if missing)
  - run_id (auto-gen if missing)
  - done_endpt (auto-gen if missing)

trace format: <trace_id>:<epoch_time>
new leg = same trace_id, new epoch
```

**Step 1: Generate Flow ID + Validate**

```
flow_id = <username>:<trace_id>-<flow_label>

Validate each order:
  - cmds[] exists and non-empty
  - s3 location OR token + repo + folder
  - timeout present

Any failure → error out (fail fast)
```

**Step 2: Repackage Each Order**

```
For each order:
  - get code (s3 or git)
  - fetch SSM/Secrets Manager values
  - get target account temp credentials
  - generate presigned S3 PUT URL for callback
  - merge all with env_vars
  - encrypt everything with SOPS (auto-gen key if none provided)
  - write env_vars.env
  - write secrets.src
  - re-zip tarball
```

**Step 3: Upload to S3**

```
s3://<internal-bucket>/tmp/exec/<run_id>/<order_num>/exec.zip

Optional: stripped copy (no SOPS secrets) if copy_secrets requested
```

**Step 4: Insert Orders to DynamoDB**

```
Orders table — Key: <run_id>:<order_num>

Fields:
  trace_id, flow_id, order_name, cmds, queue_id,
  s3_location, callback_url, use_lambda,
  git (repo, token_loc, ssh_key_loc, folder) as b64,
  dependencies, status ("queued"), created_at, last_update,
  timeout, must_succeed (default: true),
  execution_url, step_function_url
```

**Step 5: Init PR Comment**

```
Uses VcsPrHelper to post initial comment on PR.

Comment body:
  #search_tag
  #run_id: <run_id>
  #flow_id: <flow_id>

  Order Summary:
  ├─ order-1: queued
  ├─ order-2: queued
  └─ order-3: queued
```

**Step 6: Kick Off Orchestrator**

```
Write init trigger:
  s3://<internal-bucket>/tmp/callbacks/runs/<run_id>/0000/result.json

S3 event fires → orchestrator Lambda invoked
```

**Response**

```
HTTP 200/400
run_id
trace_id
flow_id
done_endpt
pr_search_tag
init_pr_comment
```

---

## Part 2: execute_orders (Orchestrator Lambda)

### Trigger Mechanism

```
S3 event notification:
  prefix: tmp/callbacks/runs/
  suffix: result.json
  event:  s3:ObjectCreated:*
  → orchestrator Lambda

All triggers use the same path pattern:
  Init:     tmp/callbacks/runs/<run_id>/0000/result.json
  Workers:  tmp/callbacks/runs/<run_id>/<order_num>/result.json

Orchestrator extracts run_id from path.
```

### Flow

```mermaid
flowchart TD
    S3E["S3 Callback Event<br><i>result.json written</i>"]
    LOCK{"Lock Acquire<br><i>DynamoDB conditional put</i>"}
    EXIT1(["EXIT<br><i>already handling</i>"])
    READ["Step 1: Read State<br><i>query orders, check S3 results<br>update status, write events</i>"]
    EVAL["Step 2: Evaluate Dependencies<br><i>ready / failed / waiting</i>"]
    DISPATCH["Step 3: Dispatch Ready<br><i>Lambda or CodeBuild<br>start watchdog per order</i>"]
    CHECK{"All Done?"}
    FINAL["Step 5: Finalize<br><i>write done endpoint<br>final PR comment</i>"]
    RELEASE(["Release Lock<br><i>next callback re-triggers</i>"])

    S3E --> LOCK
    LOCK -- "acquired" --> READ --> EVAL --> DISPATCH --> CHECK
    LOCK -- "exists" --> EXIT1
    CHECK -- "yes" --> FINAL
    CHECK -- "no" --> RELEASE

    style S3E fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
    style LOCK fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style EXIT1 fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style READ fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style EVAL fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style DISPATCH fill:#3d1f00,stroke:#f97316,color:#e2e8f0
    style CHECK fill:#3d2b00,stroke:#eab308,color:#e2e8f0
    style FINAL fill:#003d2b,stroke:#10b981,color:#e2e8f0
    style RELEASE fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
```

**Lock Acquisition**

```
DynamoDB conditional put: lock:<run_id>
  - Acquired → continue
  - Exists   → EXIT (already handling this run_id)
```

**Step 1: Read State**

```
Query DynamoDB orders table: all orders for <run_id>:*

Check S3 for completed order callbacks:
  tmp/callbacks/runs/<run_id>/<order_num>/result.json

For each new result.json:
  - parse {"status", "log"}
  - update orders table status
  - write to order_events table
  - update PR comment via VcsPrHelper
```

**Step 2: Evaluate Dependencies**

```
For each "queued" order:
  - No deps              → ready
  - All deps succeeded   → ready
  - Any dep failed + must_succeed → fail this order
  - Deps still running   → skip
```

**Step 3: Dispatch (parallel)**

```
For each ready order:
  - use_lambda=true  → invoke worker Lambda
  - use_lambda=false → start CodeBuild

  - Start watchdog Step Function for this order
  - Update orders table: status → running
  - Write order_event: dispatched
  - Update PR comment
```

**Step 4: Check Completion**

```
All orders done (succeeded/failed/timed_out)?
  NO  → release lock (next S3 callback will re-trigger)
  YES → finalize
```

**Step 5: Finalize**

```
- Write job-level order_event (_job:epoch) with:
    status: succeeded/failed/timed_out
    done_endpt reference
    summary: {succeeded: N, failed: N, timed_out: N}
- Write done endpoint:
    s3://<done-bucket>/<run_id>/done
- Final PR comment update (full summary)
- Release lock: status → "completed"
```

### Job-Level Status Resolution

```
- All orders succeeded                    → job succeeded
- Any must_succeed order failed           → job failed
- Job-level timeout exceeded              → job timed_out
```

---

## Worker

Same code runs in Lambda and CodeBuild Docker container.

```
1. Fetch exec.zip from S3
2. Unpack SOPS → env vars:
   - AWS creds (target account)
   - custom env vars
   - CALLBACK_URL (presigned S3 PUT)
3. Run cmds (os.system / subprocess.Popen, no buffering)
4. Capture exit code + stdout/stderr
5. PUT to CALLBACK_URL:
   {"status": "succeeded/failed/timed_out", "log": "<stdout+stderr>"}
6. S3 event fires → orchestrator re-triggered
```

No IAM role switching. Worker only operates with target account credentials from SOPS. Callback uses presigned URL (no AWS permissions needed).

---

## Watchdog (Timeout Safety Net)

Per-order Step Function started at dispatch time.

```mermaid
flowchart TD
    CHECK["Check: result.json<br>exists in S3?"]
    EXISTS{"Exists?"}
    EXIT1(["EXIT<br><i>worker completed</i>"])
    TIMEOUT{"Timeout<br>exceeded?"}
    WRITE["Write result.json<br><i>status: timed_out</i>"]
    EXIT2(["EXIT<br><i>timed out by watchdog</i>"])
    WAIT["Wait 60s"]

    CHECK --> EXISTS
    EXISTS -- "yes" --> EXIT1
    EXISTS -- "no" --> TIMEOUT
    TIMEOUT -- "yes" --> WRITE --> EXIT2
    TIMEOUT -- "no" --> WAIT --> CHECK

    style CHECK fill:#1e3a5f,stroke:#3b82f6,color:#e2e8f0
    style EXISTS fill:#2d1052,stroke:#a855f7,color:#e2e8f0
    style EXIT1 fill:#003d2b,stroke:#10b981,color:#e2e8f0
    style TIMEOUT fill:#3d2b00,stroke:#eab308,color:#e2e8f0
    style WRITE fill:#3d0000,stroke:#ef4444,color:#e2e8f0
    style EXIT2 fill:#3d0000,stroke:#ef4444,color:#e2e8f0
    style WAIT fill:#0a3544,stroke:#06b6d4,color:#e2e8f0
```

Timeout distributed to three places: SOPS env var (worker self-enforces), DynamoDB (record keeping), Step Function (safety net).

---

## Cross-Account Execution Model

```
Repackage step (init_job):
  SSM/Secrets Manager → target account temp creds
  + env_vars + presigned callback URL
  → all encrypted via SOPS → packed into exec.zip

Worker:
  Unpack SOPS → env vars include:
    AWS_ACCESS_KEY_ID     (target account)
    AWS_SECRET_ACCESS_KEY (target account)
    AWS_SESSION_TOKEN     (target account)
    CALLBACK_URL          (presigned, no creds needed)
    CUSTOM_VAR_1, etc.

  Run cmds → operates as target account
  Callback → presigned URL, zero AWS context needed
```

No dual-credential context switching. Worker has a single execution context.

---

## S3 Layout

### Internal Bucket (1 day lifecycle)

```
s3://<internal-bucket>/
└── tmp/
    ├── exec/
    │   └── <run_id>/
    │       └── <order_num>/
    │           └── exec.zip
    │
    └── callbacks/runs/
        └── <run_id>/
            ├── 0000/
            │   └── result.json        (init trigger)
            └── <order_num>/
                └── result.json        (worker callback)
```

### Done Bucket (1 day lifecycle, separate for security)

```
s3://<done-bucket>/
└── <run_id>/
    └── done
```

### State Bucket (permanent)

```
s3://<state-bucket>/
├── ecr/terraform.tfstate
├── deploy/terraform.tfstate
└── archive/iac-ci-teardown-<sha>.zip
```

---

## DynamoDB Tables

### Orders

```
PK: <run_id>:<order_num>
TTL: 1 day

Fields: trace_id, flow_id, order_name, cmds, queue_id,
s3_location, callback_url, use_lambda, git (b64),
dependencies, status, created_at, last_update, timeout,
must_succeed, execution_url, step_function_url
```

### Order Events

```
PK: trace_id
SK: order_name:epoch
TTL: 90 days

GSI PK: order_name
GSI SK: epoch

Order-level events:
  trace_id | deploy-vpc:1708099200 | dispatched
  trace_id | deploy-vpc:1708099240 | succeeded

Job-level events (reserved name "_job"):
  trace_id | _job:1708099100 | job_started
  trace_id | _job:1708099300 | job_completed
```

### Orchestrator Locks

```
PK: lock:<run_id>
TTL: max_timeout

Fields: orchestrator_id, status (active/completed),
acquired_at, flow_id, trace_id
```

---

## Tracing

```
trace_id format: <trace_id>:<epoch_time>
  - Same trace_id across entire run
  - New epoch per significant leg

flow_id format: <username>:<trace_id>-<flow_label>
  - flow_label provided by caller or defaults to "exec"
  - Stored in DynamoDB, PR comments, passed to scheduler

Example trace across legs:
  a3f7b2c1:1708099200  (validation)
  a3f7b2c1:1708099203  (repackage)
  a3f7b2c1:1708099207  (upload)
  a3f7b2c1:1708099208  (insert)
  a3f7b2c1:1708099209  (pr_comment)
  a3f7b2c1:1708099210  (dispatch)
  a3f7b2c1:1708099240  (orch_read)
  a3f7b2c1:1708099241  (orch_eval)
  a3f7b2c1:1708099242  (orch_dispatch)
  a3f7b2c1:1708099300  (finalize)
```

---

## TTL / Cleanup Strategy

```
Presigned URLs:        default 2 hours (configurable in job_params)
Internal S3 bucket:    1 day lifecycle rule
Done S3 bucket:        1 day lifecycle rule
Orders table:          1 day DynamoDB TTL
Orchestrator locks:    TTL = max_timeout of run
Order events table:    90 day DynamoDB TTL (+ GSI for analytics)
```

Nothing runs 24/7. No manual cleanup required.

---

## Event-Driven Wave Execution Example

```mermaid
sequenceDiagram
    participant IJ as init_job
    participant S3 as S3 Callbacks
    participant OR as Orchestrator
    participant O1 as order-1
    participant O2 as order-2
    participant O3 as order-3

    IJ->>S3: write 0000/result.json (init trigger)
    S3->>OR: S3 event → invoke
    OR->>O1: dispatch (no deps)
    OR->>O2: dispatch (no deps)
    Note over OR: release lock

    O1->>S3: write result.json ✅
    S3->>OR: S3 event → invoke
    Note over OR: order-3 deps: O1 ✅, O2 running
    Note over OR: nothing to dispatch, release lock

    O2->>S3: write result.json ✅
    S3->>OR: S3 event → invoke
    Note over OR: order-3 deps: O1 ✅, O2 ✅
    OR->>O3: dispatch (deps met)
    Note over OR: release lock

    O3->>S3: write result.json ✅
    S3->>OR: S3 event → invoke
    Note over OR: all done → finalize
    OR->>S3: write done endpoint
```

```
Orders:
  order-1: no deps
  order-2: no deps
  order-3: depends on [order-1, order-2]

Timeline:

init_job writes .../0000/result.json
  → S3 event → orchestrator
  → dispatches order-1, order-2 (parallel)
  → releases lock

order-1 finishes, writes result.json
  → S3 event → orchestrator
  → acquires lock
  → order-3 deps: order-1 ✅, order-2 still running
  → nothing to dispatch
  → releases lock

order-2 finishes, writes result.json
  → S3 event → orchestrator
  → acquires lock
  → order-3 deps: order-1 ✅, order-2 ✅
  → dispatches order-3
  → releases lock

order-3 finishes, writes result.json
  → S3 event → orchestrator
  → acquires lock
  → all done → finalize
  → write done endpoint
  → release lock
```
