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

variable "state_bucket_name" {
  type        = string
  description = "Existing bootstrap state bucket that holds the applied dev foundation state."
  default     = "clos-tfstate-151620905426-eu-north-1"
}

variable "dev_state_key" {
  type        = string
  description = "State key of the applied idle dev foundation, read for VPC and ECR outputs."
  default     = "clos/dev/terraform.tfstate"
}

variable "instance_type" {
  type        = string
  description = "Single demo instance size. t3.small is the cost-minimal default; t3.medium if memory runs short."
  default     = "t3.small"

  validation {
    condition     = contains(["t3.small", "t3.medium", "t3.large"], var.instance_type)
    error_message = "Only t3.small, t3.medium or t3.large are allowed for the bounded 7-day demo."
  }
}

variable "ttl_days" {
  type        = number
  description = "Days until the instance stops itself. Bounded so a forgotten demo cannot run for months."
  default     = 7

  validation {
    condition     = var.ttl_days >= 1 && var.ttl_days <= 14
    error_message = "ttl_days must be between 1 and 14."
  }
}

variable "root_volume_gb" {
  type        = number
  description = "gp3 root volume size in GiB for images, logs and Compose volumes."
  default     = 30

  validation {
    condition     = var.root_volume_gb >= 20 && var.root_volume_gb <= 100
    error_message = "root_volume_gb must be between 20 and 100."
  }
}

variable "ssh_ingress_cidr" {
  type        = string
  description = "Optional IPv4 CIDR allowed to reach the instance over SSH, e.g. 203.0.113.10/32. Null omits the SSH rule; Session Manager is preferred."
  default     = null
  nullable    = true

  validation {
    condition     = var.ssh_ingress_cidr == null || can(cidrhost(var.ssh_ingress_cidr, 0))
    error_message = "ssh_ingress_cidr must be a valid IPv4 CIDR or null."
  }
}

variable "image_tag" {
  type        = string
  description = "Immutable ECR image tag pushed by scripts/deploy_7day_demo.ps1 before apply."
  default     = "demo-0001"

  validation {
    condition     = can(regex("^demo-[A-Za-z0-9._-]+$", var.image_tag))
    error_message = "image_tag must start with demo- because ECR repositories are immutable."
  }
}
