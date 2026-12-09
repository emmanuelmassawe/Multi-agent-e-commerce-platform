# 0032. Audit Terraform state object access in CloudTrail

- Status: accepted
- Date: 2026-12-09

## Context

The bootstrap state bucket is private and KMS-encrypted, but CloudTrail Event history does not include S3 object-level access. The bootstrap runbook requires data-event logging before the first deployment. The account currently has no trail in `eu-north-1`. The owner authorized applying the bootstrap and idle dev foundation after all preflight checks pass.

## Decision drivers

Record reads and writes to sensitive Terraform state, keep the audit destination private and encrypted, avoid a recursive trail that logs its own delivery, stay in the approved region, and retain an explicit bounded period for portfolio operations.

## Options considered

1. Rely on CloudTrail Event history. This omits S3 object data events and cannot audit state reads or writes.
2. Create a single-region trail selecting only the state bucket's object events, with a separate private KMS-encrypted audit bucket. This provides scoped audit coverage and avoids delivery recursion.
3. Log all S3 buckets in the account. This covers more activity but could include the trail destination and unrelated account buckets, increasing volume and cost without a product requirement.

## Evidence

[AWS documents](https://docs.aws.amazon.com/AmazonS3/latest/userguide/cloudtrail-logging-s3-info.html) that S3 data events are not in Event history and incur additional charges. [AWS's bucket-policy guidance](https://docs.aws.amazon.com/awscloudtrail/latest/userguide/create-s3-bucket-policy-for-cloudtrail.html) scopes CloudTrail log delivery with `aws:SourceArn`. The read-only account check on 2026-12-09 found no existing CloudTrail trail in `eu-north-1`. CloudTrail usage and audit-bucket storage have **not been measured yet**; rerun Infracost before applying.

## Decision

Accept option 2. Bootstrap defines a trail for management events and state-bucket S3 object data events. A separate audit bucket receives the trail; the trail does not select that bucket's data events. Reuse the state KMS key with a CloudTrail service grant scoped to the trail ARN. Enable log-file validation. Retain current audit objects for a provisional 90 days and noncurrent versions for 30 days; revisit this period before handling customer data or making compliance claims. Link this ADR from the Terraform code and deployment diagram.

## Consequences

The audit bucket, trail, S3 requests, KMS operations, and data events can incur usage costs. The bootstrap resource count and plan-shape guard must be updated, and the cost gate must be rerun. The trail is scoped to one region and one state bucket; it does not cover application buckets or other regions. No SNS notification destination has been approved and CloudWatch log integration would add usage cost, so those controls remain unconfigured. The 90-day period is an operator assumption, not an owner-approved legal retention rule. A successful Terraform apply is not proof of log delivery; verify trail status and a real event afterward.
