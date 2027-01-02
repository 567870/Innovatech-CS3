variable "aws_region" {
  type    = string
  default = "eu-central-1"
}

variable "employee_name" {
  description = "Full name of the employee (used for tagging)"
  type        = string
}

variable "employee_email" {
  description = "Corporate email of the employee (used to derive Linux username)"
  type        = string
}

variable "employee_role" {
  description = "RBAC role: software-engineer | platform-engineer | hr-specialist | customer-support | finance-ops | security-analyst"
  type        = string

  validation {
    condition     = contains(["software-engineer", "platform-engineer", "hr-specialist", "customer-support", "finance-ops", "security-analyst"], var.employee_role)
    error_message = "employee_role must be one of the 6 company roles."
  }
}

variable "subnet_id" {
  description = "Private App subnet ID (private_web_1a or private_web_1b)"
  type        = string
}

variable "workspace_sg_id" {
  description = "Security Group ID for digital workspaces (cs3-workspaces-sg)"
  type        = string
}

variable "workspace_instance_profile" {
  description = "IAM Instance Profile name granting SSM Session Manager access"
  type        = string
}

variable "instance_type" {
  type    = string
  default = "t3.small"
}

variable "workspace_password_hash" {
  description = "SHA-512 crypt hash for local XFCE/xRDP login via SSM port-forwarding (never plaintext)"
  type        = string
  default     = "!"
  sensitive   = true
}