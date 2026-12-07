mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }
}

run "account_budget_with_alerts" {
  command = plan

  variables {
    aws_region         = "eu-north-1"
    state_bucket_name  = "clos-state-test-123456789012"
    owner              = "test-owner"
    cost_center        = "test-portfolio"
    budget_alert_email = "alerts@example.test"
  }

  assert {
    condition     = aws_budgets_budget.monthly_account.limit_amount == "20" && aws_budgets_budget.monthly_account.time_unit == "MONTHLY"
    error_message = "The account budget must be USD 20 monthly."
  }

  assert {
    condition     = toset([for alert in aws_budgets_budget.monthly_account.notification : alert.threshold]) == toset([80, 100])
    error_message = "An alert address must receive both 80% and 100% notifications."
  }
}
