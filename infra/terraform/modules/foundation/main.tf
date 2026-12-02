data "aws_availability_zones" "available" {
  state = "available"
}

module "network" {
  source             = "../network"
  name               = "clos-${var.environment}"
  vpc_cidr           = var.vpc_cidr
  availability_zones = slice(data.aws_availability_zones.available.names, 0, 3)
  public_cidrs       = var.public_cidrs
  app_cidrs          = var.app_cidrs
  data_cidrs         = var.data_cidrs
  nat_gateway_count  = var.environment == "dev" ? 1 : 3
  tags               = var.tags
}
