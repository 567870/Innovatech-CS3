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
  description = "RBAC role: developers | platform-admins | hr-staff | support"
  type        = string

  validation {
    condition     = contains(["developers", "platform-admins", "hr-staff", "support"], var.employee_role)
    error_message = "employee_role must be one of: developers, platform-admins, hr-staff, support."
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