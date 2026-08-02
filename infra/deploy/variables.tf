variable "project_name" {
  description = "Project name prefix for all resources"
  type        = string
  # ref 4353245 - iac-ci remote executor consistency naming
  default = "iac-ci"
}

variable "image_tag" {
  description = "Docker image tag (typically git SHA)"
  type        = string
}

variable "aws_region" {
  description = "AWS region"
  type        = string
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}

variable "engine_init_lambda_name" {
  description = "Function name of the engine init_job Lambda"
  type        = string
  default     = ""
}

variable "engine_init_lambda_arn" {
  description = "ARN of the engine init_job Lambda (for invoke permission)"
  type        = string
  default     = ""
}

variable "kms_key_arn" {
  type    = string
  default = ""
}
variable "package_bucket_name" {
  type    = string
  default = ""
}
variable "package_bucket_arn" {
  type    = string
  default = ""
}
variable "tmp_bucket_name" {
  type    = string
  default = ""
}
variable "tmp_bucket_arn" {
  type    = string
  default = ""
}

variable "done_bucket_name" {
  description = "Name of the engine done S3 bucket"
  type        = string
  default     = ""
}

variable "done_bucket_arn" {
  description = "ARN of the engine done S3 bucket"
  type        = string
  default     = ""
}

variable "target_account_ids" {
  description = "Registered target AWS account IDs whose executor-remote roles the hub may assume"
  type        = set(string)
}

variable "state_bucket_arn" {
  description = "ARN of the main account Terraform state bucket used by same-account execution"
  type        = string
}

variable "lock_table_arn" {
  description = "ARN of the main account Terraform state lock table used by same-account execution"
  type        = string
}
