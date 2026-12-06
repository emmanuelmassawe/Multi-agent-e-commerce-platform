# ECR module

Creates private API and web repositories. Worker and Beat use the API image. Tags are immutable, ECR scanning runs on push, and an AWS-managed KMS key encrypts images. The provisional lifecycle policy keeps the latest 50 tagged images; review this count against rollback needs and real storage cost before deployment. The repositories are not force-deleted.

Example: `module "ecr" { source = "../ecr"; name_prefix = "clos-dev"; tags = local.tags }`. Local module code is pinned with its repository commit. A future OIDC role must have scoped push permissions; this module does not grant anonymous or cross-account access.
