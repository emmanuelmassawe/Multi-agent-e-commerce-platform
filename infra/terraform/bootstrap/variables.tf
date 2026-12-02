variable "aws_region" {
  type        = string
  description = "Approved region from ADR 0023; no default."

  validation {
    condition     = var.aws_region == "af-south-1"
    error_message = "ADR 0023 approves only af-south-1."
  }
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
