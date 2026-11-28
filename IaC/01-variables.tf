# ==============================================================================
# FILE: 01-variables.tf
# RESPONSIBILITY: Centralized Parameters for CS3 Infrastructure
# ==============================================================================

variable "aws_region" {
  description = "Primary AWS Region (EU GDPR residency)"
  type        = string
  default     = "eu-central-1"
}

variable "environment" {
  description = "Deployment environment tag"
  type        = string
  default     = "dev"
}

variable "vpc_cidr" {
  description = "CIDR block for the Main AWS VPC"
  type        = string
  default     = "10.0.0.0/16"
}

variable "internal_dns_domain" {
  description = "Private Route 53 Hosted Zone domain"
  type        = string
  default     = "innovatech.internal"
}

variable "mgmt_instance_type" {
  description = "EC2 size for Monitoring Server and GitHub Runner"
  type        = string
  default     = "t3.micro"
}

variable "k3s_server_instance_type" {
  description = "EC2 size for k3s Control Plane node"
  type        = string
  default     = "t3.small"
}

variable "k3s_agent_instance_type" {
  description = "EC2 size for k3s Worker nodes"
  type        = string
  default     = "t3.small"
}

variable "db_name" {
  description = "Existing RDS MySQL database name (kept for in-place upgrade)"
  type        = string
  default     = "labdb"
}

variable "db_username" {
  description = "Master username for RDS MySQL"
  type        = string
  default     = "admin"
}

variable "db_password" {
  description = "Master password for RDS MySQL (set in gitignored terraform.tfvars)"
  type        = string
  sensitive   = true
}

variable "budget_limit_usd" {
  description = "Monthly AWS Budget alert threshold in USD (REQ-NCA-P3-12)"
  type        = string
  default     = "25"
}

variable "budget_alert_email" {
  description = "Email address for AWS Budget alerts"
  type        = string
}