# ECS cluster module

Creates one environment-scoped ECS cluster with Container Insights enabled and a Fargate-only default capacity provider. The API, web, worker and Beat services planned in [ADR 0024](../../../../docs/adr/0024-ecs-fargate-compute.md) will use this cluster. This module creates no running tasks, public endpoints or service IAM permissions.

Example:

```hcl
module "ecs_cluster" {
  source = "../ecs-cluster"
  name   = "clos-dev"
  tags   = var.tags
}
```

Local module code is pinned to the same repository commit as its caller. Container Insights can incur charges once tasks run; obtain an Infracost estimate and review the account plan before any apply. Task roles, secret references, private subnet placement, deployment rollback and scaling belong in the later ECS service module.
