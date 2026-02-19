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
}

variable "done_bucket_name" {
  description = "Name of the engine done S3 bucket"
  type        = string
}

variable "engine_api_url" {
  description = "Base URL of the engine API Gateway"
  type        = string
}

variable "engine_api_gateway_arn" {
  description = "Execution ARN of the engine API Gateway (for IAM SigV4 invoke permission)"
  type        = string
  default     = ""
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
