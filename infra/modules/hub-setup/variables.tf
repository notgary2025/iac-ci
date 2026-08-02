variable "role_prefix" {
  description = "Prefix for IAM role names (e.g. 'iac-ci')"
  type        = string
  # ref 4353245 - iac-ci remote executor consistency naming
  default = "iac-ci"
}

variable "target_account_ids" {
  description = "Registered target AWS account IDs whose executor-remote roles may be assumed"
  type        = set(string)

  validation {
    condition     = alltrue([for account_id in var.target_account_ids : can(regex("^[0-9]{12}$", account_id))])
    error_message = "target_account_ids must contain only 12-digit AWS account IDs."
  }
}

variable "state_bucket_arn" {
  description = "ARN of the main account Terraform state bucket used by same-account execution"
  type        = string
}

variable "lock_table_arn" {
  description = "ARN of the main account Terraform state lock table used by same-account execution"
  type        = string
}
