# Private application object storage; retention follows ADR 0030.
data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  bucket_purposes = toset(["documents", "reports", "backups"])
}

data "aws_iam_policy_document" "storage_kms" {
  # checkov:skip=CKV_AWS_109:Resource * denotes this KMS key; only account root administers delegation.
  # checkov:skip=CKV_AWS_111:Account root needs administration rights to delegate scoped use via IAM.
  # checkov:skip=CKV_AWS_356:KMS key policy Resource * refers to the key being defined.
  statement {
    sid       = "EnableAccountIAMPolicies"
    actions   = ["kms:*"]
    resources = ["*"]
    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${data.aws_caller_identity.current.account_id}:root"]
    }
  }
}

resource "aws_kms_key" "storage" {
  description             = "CLOS ${var.environment} application object storage"
  enable_key_rotation     = true
  deletion_window_in_days = 30
  policy                  = data.aws_iam_policy_document.storage_kms.json
  tags                    = var.tags
}

resource "aws_kms_alias" "storage" {
  name          = "alias/clos-${var.environment}-storage"
  target_key_id = aws_kms_key.storage.key_id
}

resource "aws_s3_bucket" "storage" {
  # checkov:skip=CKV2_AWS_62:No notification destination is approved; configure before ingesting customer data.
  # checkov:skip=CKV_AWS_144:Only eu-north-1 is approved; cross-region replication needs a residency decision.
  # checkov:skip=CKV_AWS_18:Account CloudTrail data events must record object access before deployment.
  for_each      = local.bucket_purposes
  bucket        = "clos-${var.environment}-${data.aws_caller_identity.current.account_id}-${data.aws_region.current.region}-${each.key}"
  force_destroy = false
  tags          = merge(var.tags, { Name = "clos-${var.environment}-${each.key}" })
}

resource "aws_s3_bucket_public_access_block" "storage" {
  for_each                = local.bucket_purposes
  bucket                  = aws_s3_bucket.storage[each.key].id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "storage" {
  for_each = local.bucket_purposes
  bucket   = aws_s3_bucket.storage[each.key].id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_versioning" "storage" {
  for_each = local.bucket_purposes
  bucket   = aws_s3_bucket.storage[each.key].id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "storage" {
  for_each = local.bucket_purposes
  bucket   = aws_s3_bucket.storage[each.key].id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.storage.arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "storage" {
  for_each = local.bucket_purposes
  bucket   = aws_s3_bucket.storage[each.key].id
  rule {
    id     = "expire-objects-and-incomplete-uploads"
    status = "Enabled"
    expiration {
      days = 30
    }
    noncurrent_version_expiration {
      noncurrent_days = 1
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  rule {
    id     = "remove-expired-delete-markers"
    status = "Enabled"
    expiration {
      expired_object_delete_marker = true
    }
  }
}

data "aws_iam_policy_document" "storage" {
  for_each = local.bucket_purposes
  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]
    resources = [
      aws_s3_bucket.storage[each.key].arn,
      "${aws_s3_bucket.storage[each.key].arn}/*",
    ]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "storage" {
  for_each = local.bucket_purposes
  bucket   = aws_s3_bucket.storage[each.key].id
  policy   = data.aws_iam_policy_document.storage[each.key].json

  depends_on = [aws_s3_bucket_public_access_block.storage]
}
