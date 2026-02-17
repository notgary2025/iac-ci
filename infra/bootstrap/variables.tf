variable "state_bucket_name" {
  description = "Name of the S3 bucket for Terraform state storage"
  type        = string
}

variable "aws_region" {
  description = "AWS region"
  type        = string
}
