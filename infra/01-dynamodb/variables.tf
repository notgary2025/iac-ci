variable "project_name" {
  description = "Project name prefix for resource naming"
  type        = string
  default     = "iac-ci"
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
