variable "aws_region" {
  type    = string
  default = "us-east-1"
}
variable "name_prefix" {
  type    = string
  default = "iac-ci"
}
variable "tmp_bucket_name" { type = string }
variable "package_bucket_name" { type = string }
variable "done_bucket_name" { type = string }
variable "tmp_size_alarm_bytes" {
  type    = number
  default = 1073741824
}
variable "package_size_alarm_bytes" {
  type    = number
  default = 10737418240
}
variable "done_size_alarm_bytes" {
  type    = number
  default = 10737418240
}
variable "done_expiration_days" {
  type    = number
  default = 365
}
