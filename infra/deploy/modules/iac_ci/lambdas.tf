locals {
  lambdas = {
    trigger-stepf = {
      handler     = "src.services.webhook.handler.handler"
      timeout     = 30
      description = "Webhook receiver: HMAC validation, event filtering, starts Step Function"
    }
    parse-command = {
      handler     = "src.services.resolve.handler.handler"
      timeout     = 30
      description = "Parse PR comment into action + folders"
    }
    validate-and-resolve = {
      handler     = "src.services.resolve.validate_and_resolve.handler"
      timeout     = 300
      description = "Shallow clone, read configs, validate, resolve cmds, build payload"
    }
    render-pr = {
      handler     = "src.services.render.handler.handler"
      timeout     = 300
      description = "Render bounded artifact summaries into PR comments"
    }
  }
}

# Lambda functions
resource "aws_lambda_function" "functions" {
  for_each = local.lambdas

  function_name = "${var.project_name}-${each.key}"
  role          = aws_iam_role.lambda.arn
  package_type  = "Image"
  image_uri     = var.ecr_image_uri
  timeout       = each.value.timeout
  memory_size   = each.key == "validate-and-resolve" ? 512 : 256
  description   = each.value.description

  image_config {
    command = [each.value.handler]
  }

  dynamic "dead_letter_config" {
    for_each = each.key == "trigger-stepf" ? [true] : []
    content { target_arn = aws_sqs_queue.webhook_dlq.arn }
  }

  environment {
    variables = {
      PROJECT_NAME            = var.project_name
      STEP_FUNCTION_ARN       = local.step_function_arn
      LOG_LEVEL               = "INFO"
      SETTINGS_TABLE_NAME     = aws_dynamodb_table.settings.name
      LOCKS_TABLE_NAME        = aws_dynamodb_table.locks.name
      TMP_BUCKET_NAME         = var.tmp_bucket_name
      ENGINE_INIT_LAMBDA_NAME = var.engine_init_lambda_name
    }
  }

  tags = merge(var.tags, {
    Name = "${var.project_name}-${each.key}"
  })
}

resource "aws_cloudwatch_log_group" "functions" {
  for_each          = local.lambdas
  name              = "/aws/lambda/${var.project_name}-${each.key}"
  retention_in_days = var.log_retention_days
  tags              = var.tags
}
