# ==============================================================================
# FILE: 04-dns.tf
# RESPONSIBILITY: Internal Private DNS Resolution (innovatech.internal)
# ==============================================================================

resource "aws_route53_zone" "internal" {
  name    = var.internal_dns_domain
  comment = "Private DNS namespace for Innovatech Solutions internal services (REQ-NCA-P2-04)"

  vpc {
    vpc_id = aws_vpc.main.id
  }

  tags = {
    Name      = "Innovatech-Internal-DNS-Zone"
    Component = "network"
  }
}

resource "aws_route53_record" "db_dns" {
  zone_id = aws_route53_zone.internal.zone_id
  name    = "db.${var.internal_dns_domain}"
  type    = "CNAME"
  ttl     = 60
  records = [aws_db_instance.mysql_db.address]
}

resource "aws_route53_record" "monitoring_dns" {
  zone_id = aws_route53_zone.internal.zone_id
  name    = "monitoring.${var.internal_dns_domain}"
  type    = "A"
  ttl     = 60
  records = [aws_instance.monitoring_server.private_ip]
}

resource "aws_route53_record" "runner_dns" {
  zone_id = aws_route53_zone.internal.zone_id
  name    = "runner.${var.internal_dns_domain}"
  type    = "A"
  ttl     = 60
  records = [aws_instance.github_runner.private_ip]
}

resource "aws_route53_record" "k3s_dns" {
  zone_id = aws_route53_zone.internal.zone_id
  name    = "k3s.${var.internal_dns_domain}"
  type    = "A"
  ttl     = 60
  records = [aws_instance.k3s_server.private_ip]
}