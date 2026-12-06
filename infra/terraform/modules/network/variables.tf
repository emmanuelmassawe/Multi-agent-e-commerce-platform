variable "name" {
  type = string
}

variable "vpc_cidr" {
  type = string
}

variable "availability_zone_ids" {
  type = list(string)

  validation {
    condition     = length(var.availability_zone_ids) == 3 && length(distinct(var.availability_zone_ids)) == 3
    error_message = "Exactly three distinct availability zone IDs are required."
  }
}

variable "public_cidrs" {
  type = list(string)

  validation {
    condition     = length(var.public_cidrs) == 3
    error_message = "Provide one public subnet CIDR per availability zone."
  }
}

variable "app_cidrs" {
  type = list(string)

  validation {
    condition     = length(var.app_cidrs) == 3
    error_message = "Provide one private app subnet CIDR per availability zone."
  }
}

variable "data_cidrs" {
  type = list(string)

  validation {
    condition     = length(var.data_cidrs) == 3
    error_message = "Provide one isolated data subnet CIDR per availability zone."
  }
}

variable "nat_gateway_count" {
  type = number

  validation {
    condition     = contains([1, 3], var.nat_gateway_count)
    error_message = "Use one NAT gateway for development or three for multi-AZ environments."
  }
}

variable "tags" {
  type = map(string)
}

variable "flow_log_retention_days" {
  type        = number
  description = "Provisional operational flow-log retention; review before deployment."
  default     = 365
}
