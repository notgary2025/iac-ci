variable "project_name" {
  description = "Project name prefix for resource naming"
  type        = string
  default     = "iac-ci"
}

variable "ecr_image_uri" {
  description = "ECR image URI for Lambda functions"
  type        = string
}

variable "step_function_arn" {
  description = "ARN of the iac-ci Step Function"
  type        = string
}

variable "settings_table_arn" {
  description = "ARN of the settings DynamoDB table"
  type        = string
}

variable "confirmations_table_arn" {
  description = "ARN of the confirmations DynamoDB table"
  type        = string
}

variable "order_events_table_arn" {
  description = "ARN of the engine's order_events DynamoDB table"
  type        = string
}

variable "done_bucket_arn" {
  description = "ARN of the engine's done S3 bucket"
  type        = string
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
