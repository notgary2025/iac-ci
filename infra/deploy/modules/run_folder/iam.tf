# ref 4353245 - iac-ci remote executor consistency naming
locals {
  executor_remote_role_name = "${var.project_name}-executor-remote"
}

resource "aws_iam_role_policy" "prepare" {
  name = "prepare-and-submit"
  role = aws_iam_role.lambda["prepare-and-submit"].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = ["kms:GenerateDataKey", "kms:Encrypt"], Resource = var.kms_key_arn },
    { Effect = "Allow", Action = "sts:AssumeRole", Resource = "arn:aws:iam::*:role/${local.executor_remote_role_name}" },
    { Effect = "Allow", Action = ["s3:PutObject", "s3:GetObject"], Resource = ["${var.package_bucket_arn}/*", "${var.tmp_bucket_arn}/*", "${var.done_bucket_arn}/*"] },
    { Effect = "Allow", Action = "lambda:InvokeFunction", Resource = var.engine_init_lambda_arn },
    { Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"], Resource = "*" }
  ] })
}
resource "aws_iam_role_policy" "poll_done" {
  name = "poll-done"
  role = aws_iam_role.lambda["poll-done"].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [
    { Effect = "Allow", Action = "s3:GetObject", Resource = "${var.done_bucket_arn}/*" },
    { Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"], Resource = "*" }
  ] })
}
resource "aws_iam_role_policy" "collect" {
  name   = "collect"
  role   = aws_iam_role.lambda["collect"].id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"], Resource = "*" }] })
}
resource "aws_iam_role_policy" "sfn" {
  name   = "invoke"
  role   = aws_iam_role.sfn.id
  policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Action = "lambda:InvokeFunction", Resource = [for function in aws_lambda_function.this : function.arn] }] })
}
