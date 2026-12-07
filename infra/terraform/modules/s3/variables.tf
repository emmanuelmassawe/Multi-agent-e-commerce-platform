variable "environment" {
  type        = string
  description = "Environment name used in globally unique bucket names."

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be dev, staging or prod."
  }
}

variable "tags" {
  type        = map(string)
  description = "Project, environment, owner and cost-center tags."
}
