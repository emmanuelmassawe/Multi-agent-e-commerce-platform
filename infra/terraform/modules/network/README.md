# Network module

Creates a VPC in three distinct AZs with public ALB subnets, private app subnets and isolated data subnets. Only app subnets have NAT default routes. The data route tables have no Internet route. S3 uses gateway endpoints; ECR API/DKR, CloudWatch Logs and Secrets Manager use private interface endpoints. Endpoint ingress is limited to HTTPS from the app subnets.

Example from an environment root:

```hcl
module "network" {
  source             = "../../modules/network"
  name               = "clos-dev"
  vpc_cidr           = "10.20.0.0/16"
  availability_zone_ids = ["afs1-az1", "afs1-az2", "afs1-az3"]
  public_cidrs       = ["10.20.0.0/24", "10.20.1.0/24", "10.20.2.0/24"]
  app_cidrs          = ["10.20.10.0/24", "10.20.11.0/24", "10.20.12.0/24"]
  data_cidrs         = ["10.20.20.0/24", "10.20.21.0/24", "10.20.22.0/24"]
  nat_gateway_count  = 1
  tags = {
    project     = "clos"
    env         = "dev"
    owner       = "replace-with-approved-owner"
    cost-center = "replace-with-approved-cost-center"
  }
}
```

The local module is versioned with the repository commit. Three NAT gateways avoid a single-AZ egress dependency in staging/production; one is an explicit development cost tradeoff. The module closes the default security group and sends VPC flow logs to CloudWatch for a provisional 365 days; the owner must review that operational retention before deployment. The module does not create ALB or workload security groups. DNS, route tables and endpoint availability must be confirmed in a real regional plan. The four interface endpoints, NAT gateways and flow logs have ongoing charges; cost is **not measured yet**.
