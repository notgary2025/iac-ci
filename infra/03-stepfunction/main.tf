terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
  }
}

resource "aws_iam_role" "stepfunction" {
  name = "${var.project_name}-stepfunction-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "states.amazonaws.com"
      }
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy" "stepfunction" {
  name = "${var.project_name}-stepfunction-policy"
  role = aws_iam_role.stepfunction.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["lambda:InvokeFunction"]
      Resource = values(var.lambda_arns)
    }]
  })
}

resource "aws_sfn_state_machine" "iac_ci" {
  name     = var.project_name
  role_arn = aws_iam_role.stepfunction.arn

  definition = jsonencode({
    StartAt = "ParseCommand"
    States = {
      ParseCommand = {
        Type     = "Task"
        Resource = var.lambda_arns["parse-command"]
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
        Resource = var.lambda_arns["post-confirmation"]
        Next     = "WaitForDestroyConfirmation"
      }
      WaitForDestroyConfirmation = {
        Type        = "Wait"
        SecondsPath = "$.destroy_wait_seconds"
        Next        = "CheckDestroyConfirmation"
      }
      CheckDestroyConfirmation = {
        Type     = "Task"
        Resource = var.lambda_arns["check-confirmation"]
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
        Resource = var.lambda_arns["post-confirmation"]
        Next     = "WaitForApplyConfirmation"
      }
      WaitForApplyConfirmation = {
        Type        = "Wait"
        SecondsPath = "$.apply_wait_seconds"
        Next        = "CheckApplyConfirmation"
      }
      CheckApplyConfirmation = {
        Type     = "Task"
        Resource = var.lambda_arns["check-confirmation"]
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
        Resource = var.lambda_arns["confirmation-expired"]
        Next     = "Done"
      }

      # --- Main execution flow ---
      ValidateAndBuild = {
        Type     = "Task"
        Resource = var.lambda_arns["validate-and-build"]
        Next     = "SubmitToEngine"
      }

      SubmitToEngine = {
        Type     = "Task"
        Resource = var.lambda_arns["submit-to-engine"]
        Next     = "PollForDone"
      }

      PollForDone = {
        Type     = "Task"
        Resource = var.lambda_arns["poll-done"]
        Next     = "IsDone"
      }

      IsDone = {
        Type = "Choice"
        Choices = [
          { Variable = "$.done", BooleanEquals = true, Next = "RenderPR" },
          { Variable = "$.timed_out", BooleanEquals = true, Next = "RenderTimeout" },
        ]
        Default = "WaitBeforePoll"
      }

      WaitBeforePoll = {
        Type        = "Wait"
        SecondsPath = "$.poll_interval"
        Next        = "PollForDone"
      }

      RenderPR = {
        Type     = "Task"
        Resource = var.lambda_arns["render-pr"]
        Next     = "Done"
      }

      RenderTimeout = {
        Type     = "Task"
        Resource = var.lambda_arns["render-timeout"]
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

output "state_machine_arn" {
  value = aws_sfn_state_machine.iac_ci.arn
}
