# ==============================================================================
# FILE: 11-budget.tf
# RESPONSIBILITY: Day-1 Monthly Cost Governance & Alerting (REQ-NCA-P3-12)
# ==============================================================================

resource "aws_budgets_budget" "cs3_monthly_budget" {
  name         = "cs3-innovatech-monthly-budget"
  budget_type  = "COST"
  limit_amount = var.budget_limit_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_alert_email]
  }
}