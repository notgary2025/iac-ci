locals {
  names = ["prepare-and-submit", "poll-done", "collect"]
}
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}
resource "aws_iam_role" "lambda" {
  for_each           = toset(local.names)
  name               = "${var.project_name}-run-folder-${each.key}"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = "lambda.amazonaws.com" }, Action = "sts:AssumeRole" }] })
}
resource "aws_iam_role" "sfn" {
  name               = "${var.project_name}-run-folder-sfn"
  assume_role_policy = jsonencode({ Version = "2012-10-17", Statement = [{ Effect = "Allow", Principal = { Service = "states.amazonaws.com" }, Action = "sts:AssumeRole" }] })
}
