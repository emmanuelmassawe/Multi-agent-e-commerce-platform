variable "name" {
  type        = string
  description = "Environment-scoped ECS cluster name."
}

variable "tags" {
  type        = map(string)
  description = "Project, environment, owner and cost-center tags."
}
