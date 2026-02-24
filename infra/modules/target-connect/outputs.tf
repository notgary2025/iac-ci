output "executor_remote_role_arn" {
  description = "ARN of the executor-remote role"
  value       = aws_iam_role.executor_remote.arn
}
