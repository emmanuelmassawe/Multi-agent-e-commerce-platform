# Environment foundation

Selects three available AZs in the explicitly provided region and calls the [network module](../network/README.md). Development uses one NAT gateway; staging and production use one per AZ. Example: `module "foundation" { source = "../../modules/foundation"; environment = "dev"; vpc_cidr = "10.20.0.0/16"; public_cidrs = ["10.20.0.0/24", "10.20.1.0/24", "10.20.2.0/24"]; app_cidrs = ["10.20.10.0/24", "10.20.11.0/24", "10.20.12.0/24"]; data_cidrs = ["10.20.20.0/24", "10.20.21.0/24", "10.20.22.0/24"]; tags = local.tags }`.

The module is versioned with the repository commit. A selected region must expose at least three AZs. Plan against the approved account before applying.
