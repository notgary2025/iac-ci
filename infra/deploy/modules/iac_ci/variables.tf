variable "project_name" {
  description = "Project name prefix for resource naming"
  type        = string
  default     = "iac-ci"
}

variable "ecr_image_uri" {
  description = "ECR image URI for Lambda functions (repo_url:tag)"
  type        = string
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

variable "assume_role_arns" {
  description = "IAM role ARNs that iac-ci Lambdas can assume for cross-account access"
  type        = list(string)
  default     = []
}
variable "tmp_bucket_name" { type = string }
variable "tmp_bucket_arn" { type = string }
variable "done_bucket_arn" { type = string }
variable "run_folder_state_machine_arn" { type = string }
variable "log_retention_days" {
  description = "CloudWatch log retention for all iac-ci workloads"
  type        = number
  default     = 14
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
