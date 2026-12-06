variable "aws_region" {
  type        = string
  description = "Approved AWS region from ADR 0029; no default."

  validation {
    condition     = var.aws_region == "eu-north-1"
    error_message = "ADR 0029 approves only eu-north-1."
  }
}

variable "owner" {
  type = string
}

variable "cost_center" {
  type = string
}
