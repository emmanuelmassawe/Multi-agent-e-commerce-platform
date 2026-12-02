variable "aws_region" {
  type        = string
  description = "Approved AWS region from ADR 0023; no default."

  validation {
    condition     = var.aws_region == "af-south-1"
    error_message = "ADR 0023 approves only af-south-1."
  }
}

variable "owner" {
  type = string
}

variable "cost_center" {
  type = string
}
