variable "aws_region" {
  type        = string
  description = "Approved data-residency region from ADR 0023; no default."
}

variable "owner" {
  type = string
}

variable "cost_center" {
  type = string
}
