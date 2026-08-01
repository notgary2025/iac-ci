variable "project_name" { type = string }
variable "ecr_image_uri" { type = string }
variable "kms_key_arn" { type = string }
variable "package_bucket_name" { type = string }
variable "package_bucket_arn" { type = string }
variable "tmp_bucket_name" { type = string }
variable "tmp_bucket_arn" { type = string }
variable "done_bucket_name" { type = string }
variable "done_bucket_arn" { type = string }
variable "engine_init_lambda_arn" { type = string }
variable "engine_init_lambda_name" { type = string }
variable "tags" { type = map(string) }
variable "log_retention_days" {
  type    = number
  default = 14
}
