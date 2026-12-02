variable "aws_region" {
  type        = string
  description = "Approved region from ADR 0023; no default."
}

variable "state_bucket_name" {
  type        = string
  description = "Globally unique S3 bucket name for encrypted Terraform state."
}

variable "owner" {
  type = string
}

variable "cost_center" {
  type = string
}
