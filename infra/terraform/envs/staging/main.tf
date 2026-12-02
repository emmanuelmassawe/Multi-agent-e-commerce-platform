provider "aws" {
  region = var.aws_region
  default_tags {
    tags = local.tags
  }
}

locals {
  tags = {
    project     = "clos"
    env         = "staging"
    owner       = var.owner
    cost-center = var.cost_center
  }
}

module "foundation" {
  source       = "../../modules/foundation"
  environment  = "staging"
  vpc_cidr     = "10.30.0.0/16"
  public_cidrs = ["10.30.0.0/24", "10.30.1.0/24", "10.30.2.0/24"]
  app_cidrs    = ["10.30.10.0/24", "10.30.11.0/24", "10.30.12.0/24"]
  data_cidrs   = ["10.30.20.0/24", "10.30.21.0/24", "10.30.22.0/24"]
  tags         = local.tags
}
