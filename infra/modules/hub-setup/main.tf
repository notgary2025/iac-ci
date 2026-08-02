# hub-lambda-exec role — assumed by iac-ci Lambdas to perform cross-account AssumeRole

# ref 4353245 - iac-ci remote executor consistency naming
locals {
  executor_remote_role_name = "${var.role_prefix}-executor-remote"
}

resource "aws_iam_role" "hub_lambda_exec" {
  name = "${var.role_prefix}-hub-lambda-exec"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "sts:AssumeRole"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy" "hub_lambda_exec" {
  name = "${var.role_prefix}-hub-lambda-exec-policy"
  role = aws_iam_role.hub_lambda_exec.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["sts:AssumeRole"]
      Resource = concat(
        [aws_iam_role.executor_local.arn],
        [for account_id in var.target_account_ids : "arn:aws:iam::${account_id}:role/${local.executor_remote_role_name}"],
      )
    }]
  })
}

resource "aws_iam_role_policy_attachment" "hub_lambda_exec_basic" {
  role       = aws_iam_role.hub_lambda_exec.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}
