# Application S3 module

Creates separate private buckets for documents, reports and backups, with a dedicated KMS key per environment. Names include the AWS account and region. Buckets have versioning, owner-enforced object ownership, public access blocks, TLS-only policies, default SSE-KMS encryption and `force_destroy = false`. Incomplete multipart uploads are aborted after seven days. The Terraform state bucket is managed separately by `bootstrap/`.

Example:

```hcl
module "s3" {
  source      = "../s3"
  environment = "dev"
  tags        = var.tags
}
```

The owner selected a one-month retention window for these three buckets in [ADR 0030](../../../../docs/adr/0030-application-s3-retention.md). Current objects become eligible for expiration after 30 days; noncurrent versions become eligible one day after replacement or expiration, and expired delete markers are removed. This is an S3 lifecycle policy, not a guaranteed physical deletion deadline: S3 processes eligible objects asynchronously. A daily inventory/verification and explicit version-delete job are still required for a strict 30-day deadline and data-subject erasure. The policy does not set PostgreSQL, RDS, Qdrant, Redis or log retention. Versioning alone does not establish a backup or restore target. Before ingesting customer data, configure account CloudTrail data events for object access, review event notifications and access roles, and test erase and restore procedures. A future service role must receive only the bucket and KMS permissions it needs. No anonymous access is granted.
