resource "aws_sfn_state_machine" "iac_ci" {
  name     = var.project_name
  role_arn = aws_iam_role.stepfunction.arn
  definition = jsonencode({
    StartAt = "ParseCommand"
    States = {
      ParseCommand = { Type = "Task", Resource = local.lambda_arns["parse-command"], Next = "RouteAction" }
      RouteAction = {
        Type = "Choice"
        Choices = [
          { Variable = "$.action", StringEquals = "apply", Next = "ApplyDisabled" },
          { Variable = "$.action", StringEquals = "destroy", Next = "DestroyDisabled" },
          { Variable = "$.action", StringEquals = "plan", Next = "ValidateAndResolve" },
          { Variable = "$.action", StringEquals = "drift", Next = "ValidateAndResolve" },
          { Variable = "$.action", StringEquals = "validate", Next = "ValidateAndResolve" },
          { Variable = "$.action", StringEquals = "report", Next = "ValidateAndResolve" },
        ]
        Default = "Done"
      }
      ApplyDisabled   = { Type = "Task", Resource = local.lambda_arns["render-pr"], Parameters = { "disabled_action" = "apply", "webhook_info.$" = "$.webhook_info", "settings.$" = "$.settings" }, Next = "Done" }
      DestroyDisabled = { Type = "Task", Resource = local.lambda_arns["render-pr"], Parameters = { "disabled_action" = "destroy", "webhook_info.$" = "$.webhook_info", "settings.$" = "$.settings" }, Next = "Done" }
      # SafeLane is intentionally named in the ASL source for auditability.
      ValidateAndResolve = { Type = "Task", Resource = local.lambda_arns["validate-and-resolve"], Catch = [{ ErrorEquals = ["ConfigResolutionError"], ResultPath = "$.error", Next = "NormalizeConfigError" }], Next = "RunFolders" }
      NormalizeConfigError = {
        Type       = "Pass"
        Parameters = { "webhook_info.$" = "$.webhook_info", "settings.$" = "$.settings", "outcomes" = [{ "folder" = "config", "status" = "infrastructure_error", "error.$" = "$.error.Cause" }], "skipped" = [] }
        Next       = "RenderPR"
      }
      RunFolders = {
        Type           = "Map"
        ItemsPath      = "$.map_items"
        MaxConcurrency = 5
        ResultPath     = "$.outcomes"
        Iterator = {
          StartAt = "RunFolder"
          States = {
            RunFolder              = { Type = "Task", Resource = "arn:aws:states:::states:startExecution.sync:2", Parameters = { "StateMachineArn" = var.run_folder_state_machine_arn, "Input.$" = "$" }, ResultSelector = { "folder.$" = "$.Input.folder", "execution_id.$" = "$.Input.execution_id", "output.$" = "$.Output" }, Catch = [{ ErrorEquals = ["States.ALL"], ResultPath = "$.error", Next = "NormalizeFolderOutcome" }], End = true }
            NormalizeFolderOutcome = { Type = "Pass", Parameters = { "folder.$" = "$.folder", "execution_id.$" = "$.execution_id", "status" = "infrastructure_error", "error.$" = "$.error.Cause" }, End = true }
          }
        }
        Next = "RenderPR"
      }
      RenderPR = { Type = "Task", Resource = local.lambda_arns["render-pr"], Next = "Done" }
      Done     = { Type = "Pass", End = true }
    }
  })

  logging_configuration {
    log_destination        = "${aws_cloudwatch_log_group.step_function.arn}:*"
    level                  = "ERROR"
    include_execution_data = true
  }
  tags = merge(var.tags, { Name = var.project_name })
}
