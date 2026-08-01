variable "project_name" {
  description = "Project name prefix for resource naming"
  type        = string
  default     = "iac-ci"
}

variable "ecr_image_uri" {
  description = "ECR image URI for Lambda functions (repo_url:tag)"
  type        = string
}

variable "order_events_table_arn" {
  description = "ARN of the engine's order_events DynamoDB table"
  type        = string
  default     = ""
}

variable "done_bucket_arn" {
  description = "ARN of the engine's done S3 bucket"
  type        = string
  default     = ""
}

variable "order_events_table_name" {
  description = "Name of the engine order_events DynamoDB table"
  type        = string
  default     = ""
}

variable "done_bucket_name" {
  description = "Name of the engine done S3 bucket"
  type        = string
  default     = ""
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
variable "run_folder_state_machine_arn" { type = string }

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
