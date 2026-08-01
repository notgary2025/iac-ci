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
    post-confirmation = {
      handler     = "src.confirmation.post_handler.handler"
      timeout     = 30
      description = "Post apply/destroy confirmation prompt to PR"
    }
    check-confirmation = {
      handler     = "src.confirmation.check_handler.handler"
      timeout     = 30
      description = "Check if user confirmed apply/destroy"
    }
    confirmation-expired = {
      handler     = "src.confirmation.expired_handler.handler"
      timeout     = 30
      description = "Update PR comment to show confirmation expiry"
    }
    validate-and-resolve = {
      handler     = "src.services.resolve.validate_and_resolve.handler"
      timeout     = 300
      description = "Shallow clone, read configs, validate, resolve cmds, build payload"
    }
    build-cost-query = {
      handler     = "src.package.handler.handler"
      timeout     = 30
      description = "Build AWS Cost Explorer query from config"
    }
    submit-to-engine = {
      handler     = "src.submit.handler.handler"
      timeout     = 30
      description = "POST job payload to engine API"
    }
    poll-done = {
      handler     = "src.poll.handler.handler"
      timeout     = 30
      description = "Check S3 done endpoint"
    }
    render-pr = {
      handler     = "src.services.render.handler.handler"
      timeout     = 300
      description = "Read order_events, format + post PR comment"
    }
    render-timeout = {
      handler     = "src.render.timeout_handler.handler"
      timeout     = 30
      description = "Post timeout failure comment"
    }
    render-test-folders = {
      handler     = "src.render.test_folders_handler.handler"
      timeout     = 30
      description = "Test mode: post resolved folders as PR comment"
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

  environment {
    variables = {
      PROJECT_NAME             = var.project_name
      STEP_FUNCTION_ARN        = local.step_function_arn
      LOG_LEVEL                = "INFO"
      SETTINGS_TABLE_NAME      = aws_dynamodb_table.settings.name
      CONFIRMATIONS_TABLE_NAME = aws_dynamodb_table.confirmations.name
      LOCKS_TABLE_NAME         = aws_dynamodb_table.locks.name
      TMP_BUCKET_NAME          = var.tmp_bucket_name
      ORDER_EVENTS_TABLE_NAME  = var.order_events_table_name
      DONE_BUCKET_NAME         = var.done_bucket_name
      ENGINE_INIT_LAMBDA_NAME  = var.engine_init_lambda_name
    }
  }

  tags = merge(var.tags, {
    Name = "${var.project_name}-${each.key}"
  })
}
