terraform {
  required_version = ">= 1.6.0"

  backend "s3" {
    bucket               = "tf-state-hamdan-2026-lab"
    key                  = "workspaces.tfstate"
    workspace_key_prefix = "cs3-workspaces"
    region               = "eu-central-1"
    encrypt              = true
  }
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = "CS3-Innovatech"
      Environment = "dev"
      Component   = "workspace"
      ManagedBy   = "Terraform"
    }
  }
}

data "aws_ami" "ubuntu_24_04" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}

locals {
  # e.g. daan.bakker@innovatech.nl -> daan-bakker
  linux_username = replace(split("@", lower(var.employee_email))[0], ".", "-")
}

resource "aws_instance" "employee_workspace" {
  ami                         = data.aws_ami.ubuntu_24_04.id
  instance_type               = var.instance_type
  subnet_id                   = var.subnet_id
  vpc_security_group_ids      = [var.workspace_sg_id]
  iam_instance_profile        = var.workspace_instance_profile
  associate_public_ip_address = false

  root_block_device {
    volume_type           = "gp3"
    volume_size           = 20
    encrypted             = true
    delete_on_termination = true
  }

  user_data = templatefile("${path.module}/cloud-init.tftpl", {
    linux_username          = local.linux_username
    employee_role           = var.employee_role
    workspace_password_hash = var.workspace_password_hash
    ansible_b64             = filebase64("${path.module}/ansible/workspace_baseline.yml")
  })

  tags = {
    Name          = "ws-${local.linux_username}"
    EmployeeEmail = var.employee_email
    EmployeeRole  = var.employee_role
    PatchGroup    = "Innovatech-Fleet"
  }
}