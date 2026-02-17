terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
  }
}

locals {
  lambdas = {
    trigger-stepf = {
      handler = "src.webhook.handler.handler"
      timeout = 30
      description = "Webhook receiver: HMAC validation, event filtering, starts Step Function"
    }
    parse-command = {
      handler = "src.command.handler.handler"
      timeout = 30
      description = "Parse PR comment into action + folders"
    }
    post-confirmation = {
      handler = "src.confirmation.post_handler.handler"
      timeout = 30
      description = "Post apply/destroy confirmation prompt to PR"
    }
    check-confirmation = {
      handler = "src.confirmation.check_handler.handler"
      timeout = 30
      description = "Check if user confirmed apply/destroy"
    }
    confirmation-expired = {
      handler = "src.confirmation.expired_handler.handler"
      timeout = 30
      description = "Update PR comment to show confirmation expiry"
    }
    validate-and-build = {
      handler = "src.package.handler.handler"
      timeout = 300
      description = "Shallow clone, read configs, validate, resolve cmds, build payload"
    }
    build-cost-query = {
      handler = "src.package.handler.handler"
      timeout = 30
      description = "Build AWS Cost Explorer query from config"
    }
    submit-to-engine = {
      handler = "src.submit.handler.handler"
      timeout = 30
      description = "POST job payload to engine API"
    }
    poll-done = {
      handler = "src.poll.handler.handler"
      timeout = 30
      description = "Check S3 done endpoint"
    }
    render-pr = {
      handler = "src.render.handler.handler"
      timeout = 300
      description = "Read order_events, format + post PR comment"
    }
    render-timeout = {
      handler = "src.render.timeout_handler.handler"
      timeout = 30
      description = "Post timeout failure comment"
    }
  }
}

# IAM role for all Lambda functions
resource "aws_iam_role" "lambda" {
  name = "${var.project_name}-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy" "lambda" {
  name = "${var.project_name}-lambda-policy"
  role = aws_iam_role.lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "arn:aws:logs:*:*:*"
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:UpdateItem",
          "dynamodb:Query",
        ]
        Resource = [
          var.settings_table_arn,
          var.confirmations_table_arn,
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:Query"]
        Resource = var.order_events_table_arn
      },
      {
        Effect = "Allow"
        Action = [
          "ssm:GetParameter",
        ]
        Resource = "arn:aws:ssm:*:*:parameter/iac-ci/*"
      },
      {
        Effect = "Allow"
        Action = [
          "states:StartExecution",
        ]
        Resource = var.step_function_arn
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:HeadObject",
        ]
        Resource = "${var.done_bucket_arn}/*"
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# Lambda functions
resource "aws_lambda_function" "functions" {
  for_each = local.lambdas

  function_name = "${var.project_name}-${each.key}"
  role          = aws_iam_role.lambda.arn
  package_type  = "Image"
  image_uri     = var.ecr_image_uri
  timeout       = each.value.timeout
  memory_size   = each.key == "validate-and-build" ? 512 : 256
  description   = each.value.description

  image_config {
    command = [each.value.handler]
  }

  environment {
    variables = {
      PROJECT_NAME       = var.project_name
      STEP_FUNCTION_ARN  = var.step_function_arn
      LOG_LEVEL          = "INFO"
    }
  }

  tags = merge(var.tags, {
    Name = "${var.project_name}-${each.key}"
  })
}
