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

There is no automatic expiration of objects or noncurrent versions: the owner has not approved a retention schedule, and deletion must follow the data-subject and backup policies in `docs/compliance/`. Versioning alone does not establish a backup or restore target. Before ingesting customer data, configure account CloudTrail data events for object access, review event notifications and access roles, and test erase and restore procedures. A future service role must receive only the bucket and KMS permissions it needs. No anonymous access is granted.
