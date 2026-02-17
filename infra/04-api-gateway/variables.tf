variable "project_name" {
  description = "Project name prefix for resource naming"
  type        = string
  default     = "iac-ci"
}

variable "trigger_stepf_invoke_arn" {
  description = "Invoke ARN of the trigger-stepf Lambda"
  type        = string
}

variable "trigger_stepf_function_name" {
  description = "Function name of the trigger-stepf Lambda"
  type        = string
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
