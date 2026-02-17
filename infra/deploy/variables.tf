variable "project_name" {
  description = "Project name prefix for all resources"
  type        = string
  default     = "iac-ci"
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
