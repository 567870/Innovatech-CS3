# ==============================================================================
# FILE: 09-cicd-and-patching.tf
# RESPONSIBILITY: Self-Hosted GitHub Runner, SSM OS Patching & CS3 Outputs
# ==============================================================================

resource "aws_instance" "github_runner" {
  ami                    = data.aws_ami.amazon_linux_2023.id
  instance_type          = var.mgmt_instance_type
  subnet_id              = aws_subnet.private_mgmt.id
  iam_instance_profile   = aws_iam_instance_profile.runner_profile.name
  vpc_security_group_ids = [aws_security_group.runner_sg.id]
  user_data              = file("${path.module}/runner_setup.sh")

  tags = {
    Name       = "GitHub-Self-Hosted-Runner"
    Component  = "monitoring"
    PatchGroup = "Innovatech-Fleet"
  }

  depends_on = [aws_nat_gateway.nat, aws_route_table_association.private_mgmt_assoc]

  lifecycle {
    ignore_changes = [ami]
  }
}

resource "aws_ssm_association" "automated_fleet_os_updates" {
  name                = "AWS-RunShellScript"
  association_name    = "Innovatech-Automated-MultiNode-OS-Patching"
  schedule_expression = "cron(0 3 ? * SUN *)"

  targets {
    key    = "tag:PatchGroup"
    values = ["Innovatech-Fleet"]
  }

  parameters = {
    commands = <<-EOT
      #!/bin/bash
      echo "[REQ-NCA-P3-02] Starting centralized automated OS security upgrade..."
      if command -v dnf >/dev/null 2>&1; then
        dnf upgrade --security -y
      elif command -v apt-get >/dev/null 2>&1; then
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -y && apt-get dist-upgrade -y
      fi
      echo "[REQ-NCA-P3-02] Node $(hostname) patched at $(date -u)" >> /var/log/innovatech-patch-audit.log
    EOT
  }
}

output "alb_public_dns_url" {
  description = "Public URL for the Innovatech HR Self-Service Portal"
  value       = "http://${aws_lb.main_alb.dns_name}"
}

output "k3s_server_instance_id" {
  description = "Instance ID of k3s Control Plane (connect via SSM)"
  value       = aws_instance.k3s_server.id
}

output "k3s_server_private_ip" {
  description = "Private IP of k3s Control Plane"
  value       = aws_instance.k3s_server.private_ip
}

output "k3s_agent_instance_ids" {
  description = "Instance IDs of Multi-AZ k3s Worker Nodes"
  value       = { for k, v in aws_instance.k3s_agent : k => v.id }
}

output "rds_endpoint" {
  description = "Private RDS MySQL endpoint"
  value       = aws_db_instance.mysql_db.address
}

output "monitoring_server_instance_id" {
  description = "Instance ID of Monitoring-Server"
  value       = aws_instance.monitoring_server.id
}

output "internal_dns_endpoints" {
  description = "Private Route 53 DNS records"
  value = {
    database   = aws_route53_record.db_dns.fqdn
    monitoring = aws_route53_record.monitoring_dns.fqdn
    runner     = aws_route53_record.runner_dns.fqdn
    k3s        = aws_route53_record.k3s_dns.fqdn
  }
}
output "workspace_subnet_id" {
  value = aws_subnet.private_web_1a.id
}

output "workspace_sg_id" {
  value = aws_security_group.workspaces_sg.id
}

output "workspace_instance_profile" {
  value = aws_iam_instance_profile.workspace_profile.name
}
