# 0030. Thirty-day lifecycle for application S3 objects

- Status: accepted
- Date: 2026-12-07

## Context

The application S3 module defines versioned buckets for documents, reports and backups. Without a lifecycle rule, both current and old object versions remain until explicitly removed. The owner selected a one-month retention window on 2026-12-07. This decision covers those three buckets only.

## Decision drivers

Owner's retention instruction, data minimization, recoverability, versioning behavior, predictable storage use and the need for explicit data-subject erasure.

## Options considered

1. Keep objects indefinitely until an operator deletes them. This conflicts with the owner's retention choice.
2. Expire current versions after 30 days, noncurrent versions after one day, and clean up expired delete markers. This gives S3 a clear lifecycle while requiring monitoring for a strict deadline.
3. Disable bucket versioning and expire current objects after 30 days. This removes a recovery layer without solving S3's asynchronous deletion timing.

## Evidence

The owner's one-month choice is recorded in the 2026-12-07 conversation; interpret it as 30 days for Terraform. [AWS documents](https://docs.aws.amazon.com/AmazonS3/latest/userguide/lifecycle-expire-general-considerations.html) that expiration in a versioned bucket creates a delete marker and leaves the former current version as noncurrent. [AWS also states](https://docs.aws.amazon.com/AmazonS3/latest/userguide/how-to-set-lifecycle-configuration-intro.html) that lifecycle deletion is asynchronous and should not be the sole control for a fixed deletion deadline. Actual deletion delay, storage use and restore time are **not measured yet**.

## Decision

Accept option 2. In each environment's documents, reports and backups buckets, expire current versions after 30 days, noncurrent versions one day after they become noncurrent, and expired delete markers. Continue seven-day incomplete multipart cleanup. No Object Lock or cross-region replication is configured. This is an eligibility policy, not proof that every object is physically gone by day 30.

## Consequences

An explicit deletion path must enumerate and remove every object version for data-subject requests. Before storing customer data, add daily verification of objects and versions past the deadline, with a bounded cleanup job and audit record. Restore drills must use objects within the retention window. PostgreSQL/RDS, Qdrant, Redis, logs and Terraform state require separate retention decisions. The owner identified the EU as the target market, but exact countries and legal review remain open.
