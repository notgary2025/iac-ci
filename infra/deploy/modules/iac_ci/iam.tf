# --- Lambda IAM ---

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
    Statement = concat(
      [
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
            "dynamodb:DeleteItem",
          ]
          Resource = [
            aws_dynamodb_table.settings.arn,
            aws_dynamodb_table.confirmations.arn,
            aws_dynamodb_table.locks.arn,
          ]
        },
        {
          Effect = "Allow"
          Action = [
            "ssm:GetParameter",
          ]
          Resource = "arn:aws:ssm:*:*:parameter/${var.project_name}/*"
        },
        {
          Effect = "Allow"
          Action = [
            "states:StartExecution",
          ]
          Resource = local.step_function_arn
        },
        {
          Effect   = "Allow"
          Action   = ["s3:GetObject"]
          Resource = "${var.tmp_bucket_arn}/*"
        },
        {
          Effect   = "Allow"
          Action   = ["s3:ListBucket"]
          Resource = var.tmp_bucket_arn
        },
      ],
      # Engine dependencies (only added when ARNs are provided)
      var.order_events_table_arn != "" ? [{
        Effect   = "Allow"
        Action   = ["dynamodb:Query"]
        Resource = var.order_events_table_arn
      }] : [],
      var.done_bucket_arn != "" ? [
        {
          Effect = "Allow"
          Action = [
            "s3:GetObject",
            "s3:HeadObject",
          ]
          Resource = "${var.done_bucket_arn}/*"
        },
        {
          Effect   = "Allow"
          Action   = ["s3:ListBucket"]
          Resource = var.done_bucket_arn
        },
      ] : [],
      var.engine_init_lambda_arn != "" ? [{
        Effect   = "Allow"
        Action   = ["lambda:InvokeFunction"]
        Resource = var.engine_init_lambda_arn
      }] : [],
      length(var.assume_role_arns) > 0 ? [{
        Effect   = "Allow"
        Action   = ["sts:AssumeRole"]
        Resource = var.assume_role_arns
      }] : [],
    )
  })
}

resource "aws_iam_role_policy_attachment" "lambda_basic" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

# --- Step Function IAM ---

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
    Statement = [
      { Effect = "Allow", Action = ["lambda:InvokeFunction"], Resource = values(local.lambda_arns) },
      { Effect = "Allow", Action = ["states:StartExecution"], Resource = var.run_folder_state_machine_arn },
      { Effect = "Allow", Action = ["states:DescribeExecution", "states:StopExecution"], Resource = "arn:aws:states:*:*:execution:${element(split(":", var.run_folder_state_machine_arn), 6)}:*" },
      { Effect = "Allow", Action = ["events:PutTargets", "events:PutRule", "events:DescribeRule"], Resource = "arn:aws:events:*:*:rule/StepFunctionsGetEventsForStepFunctionsExecutionRule" },
    ]
  })
}
