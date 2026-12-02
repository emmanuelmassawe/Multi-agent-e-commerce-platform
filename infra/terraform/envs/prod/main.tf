provider "aws" {
  region = var.aws_region
  default_tags {
    tags = local.tags
  }
}

locals {
  tags = {
    project     = "clos"
    env         = "prod"
    owner       = var.owner
    cost-center = var.cost_center
  }
}

module "foundation" {
  source       = "../../modules/foundation"
  environment  = "prod"
  vpc_cidr     = "10.40.0.0/16"
  public_cidrs = ["10.40.0.0/24", "10.40.1.0/24", "10.40.2.0/24"]
  app_cidrs    = ["10.40.10.0/24", "10.40.11.0/24", "10.40.12.0/24"]
  data_cidrs   = ["10.40.20.0/24", "10.40.21.0/24", "10.40.22.0/24"]
  tags         = local.tags
}
