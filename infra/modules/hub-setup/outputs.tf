output "hub_lambda_exec_role_arn" {
  description = "ARN of the hub-lambda-exec role"
  value       = aws_iam_role.hub_lambda_exec.arn
}

output "executor_local_role_arn" {
  description = "ARN of the executor-local role"
  value       = aws_iam_role.executor_local.arn
}
