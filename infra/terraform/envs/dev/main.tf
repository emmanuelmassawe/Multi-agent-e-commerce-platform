provider "aws" {
  region = var.aws_region
  default_tags {
    tags = local.tags
  }
}

locals {
  tags = {
    project     = "clos"
    env         = "dev"
    owner       = var.owner
    cost-center = var.cost_center
  }
}

module "foundation" {
  source       = "../../modules/foundation"
  environment  = "dev"
  vpc_cidr     = "10.20.0.0/16"
  public_cidrs = ["10.20.0.0/24", "10.20.1.0/24", "10.20.2.0/24"]
  app_cidrs    = ["10.20.10.0/24", "10.20.11.0/24", "10.20.12.0/24"]
  data_cidrs   = ["10.20.20.0/24", "10.20.21.0/24", "10.20.22.0/24"]
  tags         = local.tags
}
