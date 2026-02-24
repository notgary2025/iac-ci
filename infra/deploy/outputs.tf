output "ecr_repo_url" {
  description = "ECR repository URL"
  value       = module.ecr.repository_url
}

output "webhook_url" {
  description = "Webhook URL: POST {url}/{trigger_id}"
  value       = module.iac_ci.webhook_url
}

output "state_machine_arn" {
  description = "Step Function state machine ARN"
  value       = module.iac_ci.state_machine_arn
}

output "settings_table_name" {
  description = "DynamoDB settings table name"
  value       = module.iac_ci.settings_table_name
}

output "confirmations_table_name" {
  description = "DynamoDB confirmations table name"
  value       = module.iac_ci.confirmations_table_name
}

output "hub_lambda_exec_role_arn" {
  description = "Hub Lambda exec role ARN (assumes executor-* roles)"
  value       = module.hub_setup.hub_lambda_exec_role_arn
}

output "executor_local_role_arn" {
  description = "Executor-local role ARN (same-account execution)"
  value       = module.hub_setup.executor_local_role_arn
}
