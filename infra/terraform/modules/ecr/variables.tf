variable "name_prefix" {
  type = string
}

variable "tags" {
  type = map(string)
}

variable "max_images" {
  type        = number
  description = "Provisional maximum count of tagged images kept per repository."
  default     = 50

  validation {
    condition     = var.max_images >= 10
    error_message = "Keep at least ten images for rollback until a deployment policy is approved."
  }
}
