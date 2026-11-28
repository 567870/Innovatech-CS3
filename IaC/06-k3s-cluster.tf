# ==============================================================================
# FILE: 06-k3s-cluster.tf
# RESPONSIBILITY: Existing ALB + 3-Node k3s Kubernetes Cluster on EC2
# ==============================================================================

resource "aws_lb" "main_alb" {
  name               = "main-alb"
  internal           = false
  load_balancer_type = "application"
  security_groups    = [aws_security_group.alb_sg.id]
  subnets            = [aws_subnet.public_1a.id, aws_subnet.public_1b.id]

  tags = {
    Name      = "Main-ALB"
    Component = "network"
  }
}

resource "aws_lb_target_group" "k3s_tg" {
  name_prefix = "k3stg-"
  port        = 30080
  protocol    = "HTTP"
  vpc_id      = aws_vpc.main.id
  target_type = "instance"

  health_check {
    path                = "/health"
    port                = "30080"
    healthy_threshold   = 2
    unhealthy_threshold = 5
    timeout             = 5
    interval            = 15
    matcher             = "200-404"
  }

  lifecycle {
    create_before_destroy = true
  }

  tags = {
    Name      = "k3s-Ingress-Target-Group"
    Component = "k3s"
  }
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main_alb.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.k3s_tg.arn
  }
}

resource "random_password" "k3s_token" {
  length  = 32
  special = false
}

# k3s Control Plane (Private App Subnet 1a)
resource "aws_instance" "k3s_server" {
  ami                    = data.aws_ami.ubuntu_2404.id
  instance_type          = var.k3s_server_instance_type
  subnet_id              = aws_subnet.private_web_1a.id
  iam_instance_profile   = aws_iam_instance_profile.k3s_profile.name
  vpc_security_group_ids = [aws_security_group.k3s_nodes_sg.id]

  root_block_device {
    volume_type = "gp3"
    volume_size = 20
    encrypted   = true
  }

  user_data = <<-EOF
    #!/bin/bash
    set -e
    apt-get update -y
    apt-get install -y curl prometheus-node-exporter
    systemctl enable --now prometheus-node-exporter
    curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="server --token ${random_password.k3s_token.result} --tls-san k3s.${var.internal_dns_domain} --write-kubeconfig-mode 644" sh -
  EOF

  depends_on = [aws_nat_gateway.nat, aws_route_table_association.private_web_1a_assoc]

  lifecycle {
    ignore_changes = [ami]
  }

  tags = {
    Name       = "k3s-Server"
    Role       = "k3s-control-plane"
    Component  = "k3s"
    PatchGroup = "Innovatech-Fleet"
  }
}

# k3s Worker Nodes (Multi-AZ in Private App 1a & 1b)
locals {
  k3s_worker_subnets = {
    "1a" = aws_subnet.private_web_1a.id
    "1b" = aws_subnet.private_web_1b.id
  }
}

resource "aws_instance" "k3s_agent" {
  for_each               = local.k3s_worker_subnets
  ami                    = data.aws_ami.ubuntu_2404.id
  instance_type          = var.k3s_agent_instance_type
  subnet_id              = each.value
  iam_instance_profile   = aws_iam_instance_profile.k3s_profile.name
  vpc_security_group_ids = [aws_security_group.k3s_nodes_sg.id]

  root_block_device {
    volume_type = "gp3"
    volume_size = 20
    encrypted   = true
  }

  user_data = <<-EOF
    #!/bin/bash
    set -e
    apt-get update -y
    apt-get install -y curl prometheus-node-exporter
    systemctl enable --now prometheus-node-exporter
    until curl -k -s https://${aws_instance.k3s_server.private_ip}:6443/ping >/dev/null 2>&1; do
      sleep 5
    done
    curl -sfL https://get.k3s.io | K3S_URL="https://${aws_instance.k3s_server.private_ip}:6443" K3S_TOKEN="${random_password.k3s_token.result}" sh -
  EOF

  depends_on = [aws_instance.k3s_server, aws_nat_gateway.nat]

  lifecycle {
    ignore_changes = [ami]
  }

  tags = {
    Name       = "k3s-Agent-${each.key}"
    Role       = "k3s-worker"
    Component  = "k3s"
    PatchGroup = "Innovatech-Fleet"
  }
}

resource "aws_lb_target_group_attachment" "k3s_agent_attach" {
  for_each         = aws_instance.k3s_agent
  target_group_arn = aws_lb_target_group.k3s_tg.arn
  target_id        = each.value.id
  port             = 30080
}