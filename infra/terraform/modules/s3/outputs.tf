output "bucket_names" {
  value = { for purpose, bucket in aws_s3_bucket.storage : purpose => bucket.id }
}

output "bucket_arns" {
  value = { for purpose, bucket in aws_s3_bucket.storage : purpose => bucket.arn }
}

output "kms_key_arn" {
  value = aws_kms_key.storage.arn
}
