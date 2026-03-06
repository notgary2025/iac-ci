resource "aws_sfn_state_machine" "iac_ci" {
  name     = var.project_name
  role_arn = aws_iam_role.stepfunction.arn

  definition = jsonencode({
    StartAt = "ParseCommand"
    States = {
      ParseCommand = {
        Type     = "Task"
        Resource = local.lambda_arns["parse-command"]
        Next     = "RouteAction"
      }

      RouteAction = {
        Type = "Choice"
        Choices = [
          { Variable = "$.action", StringEquals = "destroy", Next = "PostDestroyConfirmation" },
          { Variable = "$.action", StringEquals = "apply", Next = "PostApplyConfirmation" },
          { Variable = "$.action", StringEquals = "plan", Next = "ValidateAndBuild" },
          { Variable = "$.action", StringEquals = "report", Next = "ValidateAndBuild" },
          { Variable = "$.action", StringEquals = "drift", Next = "ValidateAndBuild" },
          { Variable = "$.action", StringEquals = "costs", Next = "ValidateAndBuild" },
          { Variable = "$.action", StringEquals = "pipeline", Next = "ValidateAndBuild" },
        ]
        Default = "Done"
      }

      # --- Destroy confirmation flow ---
      PostDestroyConfirmation = {
        Type     = "Task"
        Resource = local.lambda_arns["post-confirmation"]
        Next     = "WaitForDestroyConfirmation"
      }
      WaitForDestroyConfirmation = {
        Type        = "Wait"
        SecondsPath = "$.destroy_wait_seconds"
        Next        = "CheckDestroyConfirmation"
      }
      CheckDestroyConfirmation = {
        Type     = "Task"
        Resource = local.lambda_arns["check-confirmation"]
        Next     = "DestroyConfirmed"
      }
      DestroyConfirmed = {
        Type = "Choice"
        Choices = [
          { Variable = "$.confirmed", BooleanEquals = true, Next = "ValidateAndBuild" }
        ]
        Default = "ConfirmationExpired"
      }

      # --- Apply confirmation flow ---
      PostApplyConfirmation = {
        Type     = "Task"
        Resource = local.lambda_arns["post-confirmation"]
        Next     = "WaitForApplyConfirmation"
      }
      WaitForApplyConfirmation = {
        Type        = "Wait"
        SecondsPath = "$.apply_wait_seconds"
        Next        = "CheckApplyConfirmation"
      }
      CheckApplyConfirmation = {
        Type     = "Task"
        Resource = local.lambda_arns["check-confirmation"]
        Next     = "ApplyConfirmed"
      }
      ApplyConfirmed = {
        Type = "Choice"
        Choices = [
          { Variable = "$.confirmed", BooleanEquals = true, Next = "ValidateAndBuild" }
        ]
        Default = "ConfirmationExpired"
      }

      ConfirmationExpired = {
        Type     = "Task"
        Resource = local.lambda_arns["confirmation-expired"]
        Next     = "Done"
      }

      # --- Main execution flow ---
      ValidateAndBuild = {
        Type     = "Task"
        Resource = local.lambda_arns["validate-and-build"]
        Next     = "CheckValidation"
      }

      CheckValidation = {
        Type = "Choice"
        Choices = [
          {
            Variable  = "$.validation_error"
            IsPresent = true
            Next      = "RenderValidationError"
          }
        ]
        Default = "RenderTestFolders"
      }

      RenderValidationError = {
        Type     = "Task"
        Resource = local.lambda_arns["render-timeout"]
        Next     = "Done"
      }

      # --- Engine states (disabled for test mode) ---
      # To revert: uncomment engine states below and change
      # CheckValidation.Default from "RenderTestFolders" to "SubmitToEngine"
      #
      # SubmitToEngine → CheckSubmitSuccess → PollForDone → IsDone
      # → WaitBeforePoll (loop) | RenderPR | RenderTimeout
      # RenderSubmitError → Done

      RenderTestFolders = {
        Type     = "Task"
        Resource = local.lambda_arns["render-test-folders"]
        Next     = "Done"
      }

      Done = {
        Type = "Pass"
        End  = true
      }
    }
  })

  tags = merge(var.tags, {
    Name = var.project_name
  })
}
