# ==============================================================================
# FILE: 10-resilience.tf
# RESPONSIBILITY: CloudWatch Auto-Recovery Alarms
# ==============================================================================

resource "aws_cloudwatch_metric_alarm" "monitoring_recovery_alarm" {
  alarm_name          = "Monitoring-Server-Auto-Recovery"
  namespace           = "AWS/EC2"
  evaluation_periods  = 2
  period              = 60
  alarm_description   = "Auto-recovers Monitoring-Server if underlying hardware fails."
  alarm_actions       = ["arn:aws:automate:${var.aws_region}:ec2:recover"]
  statistic           = "Minimum"
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  metric_name         = "StatusCheckFailed_System"

  dimensions = {
    InstanceId = aws_instance.monitoring_server.id
  }
}

resource "aws_cloudwatch_metric_alarm" "k3s_server_recovery_alarm" {
  alarm_name          = "k3s-Server-Auto-Recovery"
  namespace           = "AWS/EC2"
  evaluation_periods  = 2
  period              = 60
  alarm_description   = "Auto-recovers k3s-Server if underlying hardware fails."
  alarm_actions       = ["arn:aws:automate:${var.aws_region}:ec2:recover"]
  statistic           = "Minimum"
  comparison_operator = "GreaterThanThreshold"
  threshold           = 0
  metric_name         = "StatusCheckFailed_System"

  dimensions = {
    InstanceId = aws_instance.k3s_server.id
  }
}