module "network" {
  source                = "../network"
  name                  = "clos-${var.environment}"
  vpc_cidr              = var.vpc_cidr
  availability_zone_ids = ["afs1-az1", "afs1-az2", "afs1-az3"]
  public_cidrs          = var.public_cidrs
  app_cidrs             = var.app_cidrs
  data_cidrs            = var.data_cidrs
  nat_gateway_count     = var.environment == "dev" ? 1 : 3
  tags                  = var.tags
}

module "ecr" {
  source      = "../ecr"
  name_prefix = "clos-${var.environment}"
  tags        = var.tags
}
