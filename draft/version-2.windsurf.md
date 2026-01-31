# New Platform Architecture

## ENTRY POINT
**process_trigger(**input)** [lambda func]
- **inputs**: job_parameters (b64), github_info (b64), timeout, run_id, done_endpoint (s3)
- **return**: http 200/400, run_id, done_endpt, github_search_tag
- **what**: 
  - generate trace_id
  - write event to "iac-ci-events" 
  - process api call/direct invocation
  - generate run_id, done_endpoint, github_search_tag if not provided
  - write values to "iac-ci-runs"
  - trigger **init_jobs(run_id,trace_id)** - sync call
  - if 200: trigger **update_and_schedule(run_id,trace_id)**
  - else: return 400

**init_jobs(run_id,src_trace_id)**
- generate trace_id, write event to "iac-ci-events"
- look up <run_id>:inputs
- process inputs, insert jobs into "iac-ci-queue"
  - <run_id>:<job_num>: trigger_id, trace_id, job_name, job_params, status=queue, created_at, last_update, expire_at, s3 zip location, aws_ssm_store, aws_secrets_manager, aws_kms_key, dependencies, timeout, must_succeed
- write event to "iac-ci-events"

## RUNNING
**update_and_schedule(run_id,src_trace_id)** [step function] ==> (check_queue,load_job,status_update,wait)

**check_queue(run_id,src_trace_id,delay=None)**
- generate trace_id, write event to "iac-ci-events"
- check "iac-ci-queue" for <run_id>:failed:
  - codebuild jobs running? trigger **codebuild_func(run_id,trace_id,stop=True)**
  - lambda job running? write <run_id>:failed_completely
  - trigger **status_update(run_id,trace_id,done="failed")**
- elif all successful: trigger **status_update(run_id,trace_id,done="successful")**
- else: trigger **load_job(run_id,trace_id)**

**load_job(run_id,src_trace_id)** [lambda func]
- generate trace_id, write event to "iac-ci-events"
- check active jobs for timeout
  - codebuild: trigger **codebuild_func(run_id,trace_id,stop=True)**
- check jobs to load from "iac-ci-queue":
  - get ssm/secrets, create json, encrypt with sops + aws_kms_key
  - generate temp s3 location
  - unzip, insert encrypted string, zip back, upload to temp s3
  - trigger:
    - codebuild: **run_codebuild(run_id,job_num,trace_id,s3_location)**
    - lambda: **run_lambda(run_id,job_num,trace_id,s3_location)**
- write event to "iac-ci-events"
- trigger **wait(run_id,trace_id,triggered=True)**

**wait(run_id,trace_id)**
- generate trace_id, write event to "iac-ci-events"
- if triggered: sleep(120), else: sleep(20)
- write event to "iac-ci-events"
- trigger **check_queue(run_id,trace_id)**

**run_codebuild(run_id,job_num,src_trace_id,s3_location)** [step_func]
- trigger_codebuild()
- wait_for_cloudwatch_event_codebuild_to_complete()
- update_iac_ci_queue_with_codebuild_status

**run_lambda(run_id,job_num,src_trace_id,s3_location)** [step_func]
- trigger_lambda() sync
- update_iac_ci_queue_with_lambda_status
