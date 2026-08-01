resource "aws_sfn_state_machine" "this" {
  name     = "${var.project_name}-run-folder"
  role_arn = aws_iam_role.sfn.arn
  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.step_function.arn}:*"
    level                  = "ERROR"
    include_execution_data = true
  }
  definition = jsonencode({
    StartAt = "ValidateAction"
    States = {
      ValidateAction = {
        Type = "Choice"
        Choices = [for action in ["plan", "drift", "validate", "report"] : {
          Variable = "$.action", StringEquals = action, Next = "PrepareAndSubmit"
        }]
        Default = "RejectUnsafeAction"
      }
      RejectUnsafeAction = { Type = "Fail", Error = "UnsafeAction", Cause = "Only plan, drift, validate, and report are allowed" }
      PrepareAndSubmit = {
        Type       = "Task"
        Resource   = aws_lambda_function.this["prepare-and-submit"].arn
        ResultPath = "$.result"
        Catch      = [{ ErrorEquals = ["CredentialExpiredError"], ResultPath = "$.error", Next = "RetryAfterTaskCredentialExpiry" }]
        Next       = "PollDone"
      }
      PollDone = {
        Type       = "Task"
        Resource   = aws_lambda_function.this["poll-done"].arn
        Parameters = { "exec_id.$" = "$.result.exec_id", "budget.$" = "$.budget", "attempt.$" = "$.result.attempt" }
        ResultPath = "$.result"
        Catch      = [{ ErrorEquals = ["CredentialExpiredError"], ResultPath = "$.error", Next = "RetryAfterTaskCredentialExpiry" }]
        Next       = "RetryOnCredentialExpiry"
      }
      RetryOnCredentialExpiry = {
        Type = "Choice"
        Choices = [{
          And = [
            { Variable = "$.result.succeeded", BooleanEquals = false },
            { Variable = "$.result.credential_expired", BooleanEquals = true },
            { Variable = "$.result.attempt", NumericLessThan = 1 }
          ]
          Next = "IncrementAttempt"
        }]
        Default = "Collect"
      }
      RetryAfterTaskCredentialExpiry = {
        Type    = "Choice"
        Choices = [{ Variable = "$.attempt", NumericLessThan = 1, Next = "IncrementAttemptAfterCatch" }]
        Default = "CredentialExpiryRetryExhausted"
      }
      CredentialExpiryRetryExhausted = { Type = "Fail", Error = "CredentialExpiryRetryExhausted", Cause = "credential expiry persisted after one retry" }
      IncrementAttemptAfterCatch = {
        Type       = "Pass"
        Parameters = { "attempt.$" = "States.MathAdd($.attempt, 1)", "run_id.$" = "$.run_id", "folder.$" = "$.folder", "action.$" = "$.action", "budget.$" = "$.budget", "folder_config.$" = "$.folder_config", "upstream_urls.$" = "$.upstream_urls" }
        Next       = "PrepareAndSubmit"
      }
      IncrementAttempt = {
        Type       = "Pass"
        Parameters = { "attempt.$" = "States.MathAdd($.result.attempt, 1)", "run_id.$" = "$.run_id", "folder.$" = "$.folder", "action.$" = "$.action", "budget.$" = "$.budget", "folder_config.$" = "$.folder_config", "upstream_urls.$" = "$.upstream_urls" }
        Next       = "PrepareAndSubmit"
      }
      Collect = {
        Type       = "Task"
        Resource   = aws_lambda_function.this["collect"].arn
        Parameters = { "exec_id.$" = "$.result.exec_id", "succeeded.$" = "$.result.succeeded", "credential_expired.$" = "$.result.credential_expired", "steps.$" = "$.result.steps", "error.$" = "$.result.error", "pointers.$" = "$.result.pointers" }
        End        = true
      }
    }
  })
}
