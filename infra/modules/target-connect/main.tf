# executor-remote role — deployed in target accounts, assumed by hub-lambda-exec

# ref 4353245 - iac-ci remote executor consistency naming
locals {
  executor_remote_role_name = "${var.role_prefix}-executor-remote"
}

resource "aws_iam_role" "executor_remote" {
  name = local.executor_remote_role_name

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
  name = "${local.executor_remote_role_name}-policy"
  role = aws_iam_role.executor_remote.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "TerraformStateReadWrite"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = "${var.state_bucket_arn}/*"
      },
      {
        Sid      = "TerraformStateList"
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = var.state_bucket_arn
      },
      {
        Sid      = "TerraformLockReadWrite"
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem", "dynamodb:UpdateItem", "dynamodb:DescribeTable"]
        Resource = var.lock_table_arn
      },
      {
        Sid    = "DenyInfrastructureMutationOutsideStateAndLock"
        Effect = "Deny"
        Action = ["iam:*", "cloudformation:*", "ec2:Run*", "ec2:Terminate*", "ec2:Create*", "ec2:Delete*", "ec2:Modify*", "s3:CreateBucket", "s3:DeleteBucket", "s3:PutBucket*", "dynamodb:CreateTable", "dynamodb:DeleteTable", "dynamodb:UpdateTable"]
        NotResource = [
          var.state_bucket_arn,
          "${var.state_bucket_arn}/*",
          var.lock_table_arn,
        ]
      },
    ]
  })
}

resource "aws_iam_role_policy_attachment" "executor_remote_read_only" {
  role       = aws_iam_role.executor_remote.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}
