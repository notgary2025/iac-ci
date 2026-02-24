variable "role_prefix" {
  description = "Prefix for IAM role names (e.g. 'iac-ci')"
  type        = string
}

variable "executor_policy_statements" {
  description = "Additional IAM policy statements for the executor-local role"
  type        = list(any)
  default     = []
}
