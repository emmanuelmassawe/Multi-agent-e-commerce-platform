# Network module

Creates a VPC in three distinct AZs with public ALB subnets, private app subnets and isolated data subnets. App subnets have NAT default routes only when NAT gateways are enabled; the data route tables have no Internet route. S3 uses a gateway endpoint. ECR API/DKR, CloudWatch Logs and Secrets Manager interface endpoints are optional and their ingress is limited to HTTPS from the app subnets. ADR 0031 disables NAT and interface endpoints for the idle dev foundation; no private ECS task can run there until its connectivity is planned and tested.

Example from an environment root:

```hcl
module "network" {
  source             = "../../modules/network"
  name               = "clos-dev"
  vpc_cidr           = "10.20.0.0/16"
  availability_zone_ids = ["eun1-az1", "eun1-az2", "eun1-az3"]
  public_cidrs       = ["10.20.0.0/24", "10.20.1.0/24", "10.20.2.0/24"]
  app_cidrs          = ["10.20.10.0/24", "10.20.11.0/24", "10.20.12.0/24"]
  data_cidrs         = ["10.20.20.0/24", "10.20.21.0/24", "10.20.22.0/24"]
  nat_gateway_count  = 1
  enable_interface_endpoints = true
  tags = {
    project     = "clos"
    env         = "dev"
    owner       = "replace-with-approved-owner"
    cost-center = "replace-with-approved-cost-center"
  }
}
```

The local module is versioned with the repository commit. Three NAT gateways avoid a single-AZ egress dependency in staging/production; zero is valid for an idle network with no application egress. The module closes the default security group and sends VPC flow logs to CloudWatch for a provisional 365 days; the owner must review that operational retention before deployment. The module does not create ALB or workload security groups. DNS, route tables and endpoint availability must be confirmed in a real regional plan. The first dev plan's priced subtotal and limits are recorded in [AWS cost evidence](../../../../docs/costs.md); the revised network has **not been measured yet**.
