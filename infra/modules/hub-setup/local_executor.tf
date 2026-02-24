# executor-local role — assumed by hub-lambda-exec for same-account execution

resource "aws_iam_role" "executor_local" {
  name = "${var.role_prefix}-executor-local"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "sts:AssumeRole"
      Principal = {
        AWS = aws_iam_role.hub_lambda_exec.arn
      }
    }]
  })
}

resource "aws_iam_role_policy" "executor_local" {
  count = length(var.executor_policy_statements) > 0 ? 1 : 0

  name = "${var.role_prefix}-executor-local-policy"
  role = aws_iam_role.executor_local.id

  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = var.executor_policy_statements
  })
}
