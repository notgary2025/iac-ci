# executor-remote role — deployed in target accounts, assumed by hub-lambda-exec

resource "aws_iam_role" "executor_remote" {
  name = "${var.role_prefix}-executor-remote"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = "sts:AssumeRole"
      Principal = {
        AWS = var.hub_lambda_exec_role_arn
      }
      Condition = { StringEquals = { "sts:ExternalId" = var.external_id } }
    }]
  })
}

resource "aws_iam_role_policy" "executor_remote" {
  count = length(var.executor_policy_statements) > 0 ? 1 : 0

  name = "${var.role_prefix}-executor-remote-policy"
  role = aws_iam_role.executor_remote.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(var.executor_policy_statements, [{
      Sid      = "DenyInfrastructureMutation"
      Effect   = "Deny"
      Action   = ["iam:*", "cloudformation:*", "ec2:Run*", "ec2:Terminate*", "ec2:Create*", "ec2:Delete*", "s3:Delete*", "s3:PutBucket*", "dynamodb:Delete*", "dynamodb:Update*", "dynamodb:PutItem"]
      Resource = "*"
    }])
  })
}
