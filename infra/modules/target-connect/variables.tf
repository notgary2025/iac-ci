variable "role_prefix" {
  description = "Prefix for IAM role names (e.g. 'iac-ci')"
  type        = string
}

variable "hub_lambda_exec_role_arn" {
  description = "ARN of the hub-lambda-exec role that can assume this role"
  type        = string
}

variable "executor_policy_statements" {
  description = "IAM policy statements for the executor-remote role"
  type        = list(any)
  default     = []
}

variable "external_id" {
  description = "Required sts:ExternalId shared only with the registered target account"
  type        = string
}
