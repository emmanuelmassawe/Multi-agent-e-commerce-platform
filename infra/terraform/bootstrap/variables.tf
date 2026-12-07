variable "aws_region" {
  type        = string
  description = "Approved region from ADR 0029; no default."

  validation {
    condition     = var.aws_region == "eu-north-1"
    error_message = "ADR 0029 approves only eu-north-1."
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

variable "budget_alert_email" {
  type        = string
  description = "Optional address for 80% and 100% actual-cost alerts on the USD 20 account budget."
  default     = null

  validation {
    condition     = var.budget_alert_email == null || can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.budget_alert_email))
    error_message = "Provide a valid email address or leave it unset."
  }
}
