output "state_bucket_name" {
  value = aws_s3_bucket.state.id
}

output "state_kms_key_arn" {
  value = aws_kms_key.state.arn
}

output "monthly_budget_id" {
  value = aws_budgets_budget.monthly_account.id
}
