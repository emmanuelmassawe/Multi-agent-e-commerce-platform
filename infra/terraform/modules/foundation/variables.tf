variable "environment" {
  type = string

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be dev, staging or prod."
  }
}

variable "vpc_cidr" {
  type = string
}

variable "public_cidrs" {
  type = list(string)
}

variable "app_cidrs" {
  type = list(string)
}

variable "data_cidrs" {
  type = list(string)
}

variable "tags" {
  type = map(string)
}
