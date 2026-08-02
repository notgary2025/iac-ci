variable "role_prefix" {
  description = "Prefix for IAM role names (e.g. 'iac-ci')"
  type        = string
  # ref 4353245 - iac-ci remote executor consistency naming
  default = "iac-ci"
}

variable "hub_lambda_exec_role_arn" {
  description = "ARN of the hub-lambda-exec role that can assume this role"
  type        = string
}

variable "state_bucket_arn" {
  description = "ARN of the target account Terraform state bucket"
  type        = string
}

variable "lock_table_arn" {
  description = "ARN of the target account Terraform state lock table"
  type        = string
}

variable "external_id" {
  description = "Required sts:ExternalId shared only with the registered target account"
  type        = string
}
