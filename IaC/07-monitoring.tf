# ==============================================================================
# FILE: 07-monitoring.tf
# RESPONSIBILITY: Existing Dedicated Observability Server (Prometheus/Grafana/Loki)
# ==============================================================================

data "cloudinit_config" "monitoring_setup" {
  gzip          = true
  base64_encode = true

  part {
    content_type = "text/cloud-config"
    content = yamlencode({
      write_files = [
        {
          path        = "/var/lib/grafana/dashboards/innovatech-cs3-dashboard.json"
          encoding    = "b64"
          permissions = "0644"
          content     = filebase64("${path.module}/../Monitoring/innovatech-cs3-dashboard.json")
        }
      ]
    })
  }

  part {
    content_type = "text/x-shellscript"
    content      = file("${path.module}/monitoring_setup.sh")
  }
}

resource "aws_instance" "monitoring_server" {
  ami                         = data.aws_ami.amazon_linux_2023.id
  instance_type               = var.mgmt_instance_type
  subnet_id                   = aws_subnet.private_mgmt.id
  iam_instance_profile        = aws_iam_instance_profile.monitoring_profile.name
  vpc_security_group_ids      = [aws_security_group.monitoring_sg.id]
  user_data_replace_on_change = false
  user_data                   = data.cloudinit_config.monitoring_setup.rendered

  lifecycle {
    ignore_changes = [ami, user_data]
  }

  tags = {
    Name       = "Monitoring-Server"
    Component  = "monitoring"
    PatchGroup = "Innovatech-Fleet"
  }
}