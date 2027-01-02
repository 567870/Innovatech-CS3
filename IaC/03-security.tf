# ==============================================================================
# FILE: 03-security.tf
# RESPONSIBILITY: Zero Trust Security Groups, SSM Roles & Employee RBAC Groups
# REQUIREMENTS: REQ-NCA-P3-06, REQ-NCA-P3-07, REQ-NCA-P3-09, REQ-NCA-P3-10
# ==============================================================================

# ------------------------------------------------------------------------------
# PART A: STATEFUL SECURITY GROUPS (Reused CS2 names kept for in-place update)
# ------------------------------------------------------------------------------

resource "aws_security_group" "alb_sg" {
  name        = "main-alb-sg"
  description = "Allow inbound HTTP from internet"
  vpc_id      = aws_vpc.main.id

  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name      = "sg-alb"
    Component = "network"
  }
}

resource "aws_security_group" "monitoring_sg" {
  name        = "main-monitoring-sg"
  description = "Allow internal and hybrid access to Observability Stack"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "Grafana UI from internal VPC"
    from_port   = 3000
    to_port     = 3000
    protocol    = "tcp"
    cidr_blocks = [var.vpc_cidr]
  }

  ingress {
    description = "Prometheus UI from internal VPC"
    from_port   = 9090
    to_port     = 9090
    protocol    = "tcp"
    cidr_blocks = [var.vpc_cidr]
  }

  ingress {
    description = "Loki HTTP log ingestion from k3s and workspaces"
    from_port   = 3100
    to_port     = 3100
    protocol    = "tcp"
    cidr_blocks = [var.vpc_cidr]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name      = "monitoring_sg"
    Component = "monitoring"
  }
}

resource "aws_security_group" "runner_sg" {
  name        = "main-runner-sg"
  description = "Security group for GitHub self-hosted runner (Zero Inbound Ports)"
  vpc_id      = aws_vpc.main.id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name      = "runner_sg"
    Component = "monitoring"
  }
}

resource "aws_security_group" "k3s_nodes_sg" {
  name        = "cs3-k3s-nodes-sg"
  description = "Least-privilege SG for k3s control plane and worker nodes"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "HTTP Ingress NodePort strictly from ALB"
    from_port       = 30080
    to_port         = 30080
    protocol        = "tcp"
    security_groups = [aws_security_group.alb_sg.id]
  }

  ingress {
    description = "k3s API (intra-cluster)"
    from_port   = 6443
    to_port     = 6443
    protocol    = "tcp"
    self        = true
  }

  ingress {
    description = "Flannel VXLAN pod networking (intra-cluster)"
    from_port   = 8472
    to_port     = 8472
    protocol    = "udp"
    self        = true
  }

  ingress {
    description = "Kubelet metrics (intra-cluster)"
    from_port   = 10250
    to_port     = 10250
    protocol    = "tcp"
    self        = true
  }

  ingress {
    description     = "k3s API strictly from GitHub Runner"
    from_port       = 6443
    to_port         = 6443
    protocol        = "tcp"
    security_groups = [aws_security_group.runner_sg.id]
  }

  ingress {
    description     = "Node Exporter scrape strictly from Monitoring Server"
    from_port       = 9100
    to_port         = 9100
    protocol        = "tcp"
    security_groups = [aws_security_group.monitoring_sg.id]
  }

  ingress {
    description     = "HR Portal metrics scrape strictly from Monitoring Server"
    from_port       = 30081
    to_port         = 30081
    protocol        = "tcp"
    security_groups = [aws_security_group.monitoring_sg.id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name      = "sg-k3s-nodes"
    Component = "k3s"
  }
}

resource "aws_security_group" "db_sg" {
  name        = "main-db-sg"
  description = "Allow MySQL traffic strictly from Web Tier"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "MySQL 3306 strictly from k3s cluster nodes"
    from_port       = 3306
    to_port         = 3306
    protocol        = "tcp"
    security_groups = [aws_security_group.k3s_nodes_sg.id, aws_security_group.runner_sg.id]
  }

  tags = {
    Name      = "db_sg"
    Component = "database"
  }
}

resource "aws_security_group" "workspaces_sg" {
  name        = "cs3-workspaces-sg"
  description = "Zero-inbound SG for automated employee Linux workspaces (SSM only)"
  vpc_id      = aws_vpc.main.id

  egress {
    description = "Outbound HTTPS for SSM, web apps, and security updates"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "Outbound HTTP for APT package mirrors"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    description = "Internal VPC DNS resolution"
    from_port   = 53
    to_port     = 53
    protocol    = "udp"
    cidr_blocks = [var.vpc_cidr]
  }

  tags = {
    Name      = "sg-workspaces"
    Component = "workspace"
  }
}

# ------------------------------------------------------------------------------
# PART B: EC2 IAM ROLES & INSTANCE PROFILES (SSM ZERO-SSH)
# ------------------------------------------------------------------------------

resource "aws_iam_role" "monitoring_role" {
  name = "monitoring-instance-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "monitoring_ssm" {
  role       = aws_iam_role.monitoring_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy_attachment" "monitoring_ec2_readonly" {
  role       = aws_iam_role.monitoring_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEC2ReadOnlyAccess"
}

resource "aws_iam_instance_profile" "monitoring_profile" {
  name = "monitoring-instance-profile"
  role = aws_iam_role.monitoring_role.name
}

resource "aws_iam_role" "runner_role" {
  name = "github-runner-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "runner_ssm" {
  role       = aws_iam_role.runner_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_role_policy" "runner_least_privilege" {
  name = "github-runner-least-privilege"
  role = aws_iam_role.runner_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "RunnerSecretsAndSSMDiscovery"
        Effect = "Allow"
        Action = [
          "ssm:GetParameter"
        ]
        Resource = "arn:aws:ssm:${var.aws_region}:*:parameter/innovatech/cs3/*"
      },
      {
        Sid    = "RunnerDeployToK3sViaSSMDocument"
        Effect = "Allow"
        Action = [
          "ssm:SendCommand"
        ]
        Resource = [
          "arn:aws:ssm:${var.aws_region}::document/AWS-RunShellScript"
        ]
      },
      {
        Sid    = "RunnerDeployToK3sAndWorkspacesViaSSM"
        Effect = "Allow"
        Action = [
          "ssm:SendCommand"
        ]
        Resource = [
          "arn:aws:ec2:${var.aws_region}:*:instance/*"
        ]
        Condition = {
          StringEquals = {
            "aws:ResourceTag/Component" = ["k3s", "workspace"]
          }
        }
      },
      {
        Sid    = "RunnerSSMInvocationStatus"
        Effect = "Allow"
        Action = [
          "ssm:GetCommandInvocation",
          "ssm:ListCommandInvocations"
        ]
        Resource = "*"
      },
      {
        Sid    = "RunnerReadOnlyInfrastructureDiscovery"
        Effect = "Allow"
        Action = [
          "ec2:Describe*",
          "elasticloadbalancing:DescribeLoadBalancers",
          "sts:GetCallerIdentity"
        ]
        Resource = "*"
      },
      {
        Sid    = "RunnerLifecycleIAMUserLookup"
        Effect = "Allow"
        Action = [
          "iam:GetUser"
        ]
        Resource = "arn:aws:iam::*:user/*"
      },
      {
        Sid    = "RunnerLifecycleIAMScopedMutations"
        Effect = "Allow"
        Action = [
          "iam:CreateUser",
          "iam:DeleteUser",
          "iam:DeleteLoginProfile",
          "iam:TagUser",
          "iam:ListGroupsForUser",
          "iam:AddUserToGroup",
          "iam:RemoveUserFromGroup",
          "iam:ListAccessKeys",
          "iam:UpdateAccessKey",
          "iam:DeleteAccessKey",
          "iam:GetGroup"
        ]
        Resource = [
          "arn:aws:iam::*:user/innovatech/*",
          "arn:aws:iam::*:group/innovatech/*"
        ]
      },
      {
        Sid    = "RunnerWorkspaceSecrets"
        Effect = "Allow"
        Action = [
          "ssm:PutParameter",
          "ssm:DeleteParameter"
        ]
        Resource = "arn:aws:ssm:${var.aws_region}:*:parameter/innovatech/cs3/workspaces/*"
      },
      {
        Sid    = "RunnerWorkspaceProfilePassRole"
        Effect = "Allow"
        Action = [
          "iam:GetInstanceProfile"
        ]
        Resource = "arn:aws:iam::*:instance-profile/cs3-workspace-profile"
      },
      {
        Sid    = "RunnerWorkspacePassRoleOnly"
        Effect = "Allow"
        Action = [
          "iam:PassRole"
        ]
        Resource = "arn:aws:iam::*:role/cs3-workspace-role"
        Condition = {
          StringEquals = {
            "iam:PassedToService" = "ec2.amazonaws.com"
          }
        }
      },
      {
        Sid    = "RunnerWorkspaceProvisioning"
        Effect = "Allow"
        Action = [
          "ec2:RunInstances"
        ]
        Resource = "*"
      },
      {
        Sid    = "RunnerWorkspaceTagOnCreate"
        Effect = "Allow"
        Action = [
          "ec2:CreateTags"
        ]
        Resource = [
          "arn:aws:ec2:${var.aws_region}:*:instance/*",
          "arn:aws:ec2:${var.aws_region}:*:volume/*",
          "arn:aws:ec2:${var.aws_region}:*:network-interface/*"
        ]
        Condition = {
          StringEquals = {
            "ec2:CreateAction" = "RunInstances"
          }
        }
      },
      {
        Sid    = "RunnerWorkspaceTagMutations"
        Effect = "Allow"
        Action = [
          "ec2:CreateTags",
          "ec2:DeleteTags"
        ]
        Resource = "arn:aws:ec2:${var.aws_region}:*:instance/*"
        Condition = {
          StringEquals = {
            "aws:ResourceTag/Component" = "workspace"
          }
        }
      },
      {
        Sid    = "RunnerWorkspaceLifecycleScopedTermination"
        Effect = "Allow"
        Action = [
          "ec2:TerminateInstances",
          "ec2:StopInstances",
          "ec2:StartInstances",
          "ec2:ModifyInstanceAttribute"
        ]
        Resource = "arn:aws:ec2:${var.aws_region}:*:instance/*"
        Condition = {
          StringEquals = {
            "aws:ResourceTag/Component" = "workspace"
          }
        }
      },
      {
        Sid    = "RunnerWorkspaceTerraformStateBucketList"
        Effect = "Allow"
        Action = [
          "s3:ListBucket"
        ]
        Resource = "arn:aws:s3:::tf-state-hamdan-2026-lab"
      },
      {
        Sid    = "RunnerWorkspaceTerraformStateObjectsOnly"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject"
        ]
        Resource = [
          "arn:aws:s3:::tf-state-hamdan-2026-lab/cs3-workspaces/*",
          "arn:aws:s3:::tf-state-hamdan-2026-lab/workspaces.tfstate"
        ]
      }
    ]
  })
}

resource "aws_iam_instance_profile" "runner_profile" {
  name = "github-runner-profile"
  role = aws_iam_role.runner_role.name
}

resource "aws_iam_role" "k3s_role" {
  name = "cs3-k3s-node-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "k3s_ssm" {
  role       = aws_iam_role.k3s_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "k3s_profile" {
  name = "cs3-k3s-node-profile"
  role = aws_iam_role.k3s_role.name
}

resource "aws_iam_role" "workspace_role" {
  name = "cs3-workspace-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "workspace_ssm" {
  role       = aws_iam_role.workspace_role.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore"
}

resource "aws_iam_instance_profile" "workspace_profile" {
  name = "cs3-workspace-profile"
  role = aws_iam_role.workspace_role.name
}

# ------------------------------------------------------------------------------
# PART C: EMPLOYEE RBAC IAM GROUPS (Rights attached strictly to groups)
# ------------------------------------------------------------------------------

resource "aws_iam_group" "all_employees" {
  name = "ino-all-employees"
  path = "/innovatech/"
}

# ABAC least-privilege SSM access: an employee can tunnel strictly to their own EC2 workspace
# (where tag EmployeeEmail == their IAM username) and read their own workspace RDP SecureString.
resource "aws_iam_group_policy" "all_employees_workspace_ssm" {
  name  = "ino-all-employees-workspace-ssm"
  group = aws_iam_group.all_employees.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "StartSSMSessionOnOwnWorkspace"
        Effect   = "Allow"
        Action   = ["ssm:StartSession"]
        Resource = "arn:aws:ec2:${var.aws_region}:*:instance/*"
        Condition = {
          StringEquals = {
            "aws:ResourceTag/Component"     = "workspace"
            "aws:ResourceTag/EmployeeEmail" = "$${aws:username}"
          }
        }
      },
      {
        Sid      = "AllowPortForwardingDocument"
        Effect   = "Allow"
        Action   = ["ssm:StartSession"]
        Resource = "arn:aws:ssm:${var.aws_region}::document/AWS-StartPortForwardingSession"
      },
      {
        Sid      = "TerminateOwnSSMSession"
        Effect   = "Allow"
        Action   = ["ssm:TerminateSession", "ssm:ResumeSession"]
        Resource = "arn:aws:ssm:${var.aws_region}:*:session/$${aws:username}-*"
      }
    ]
  })
}

resource "aws_iam_group" "engineering" {
  name = "ino-engineering"
  path = "/innovatech/"
}

resource "aws_iam_group" "platform_engineering" {
  name = "ino-platform-engineering"
  path = "/innovatech/"
}

resource "aws_iam_group" "hr" {
  name = "ino-hr"
  path = "/innovatech/"
}

resource "aws_iam_group" "support" {
  name = "ino-support"
  path = "/innovatech/"
}

resource "aws_iam_group" "finance" {
  name = "ino-finance"
  path = "/innovatech/"
}

resource "aws_iam_group" "security" {
  name = "ino-security"
  path = "/innovatech/"
}

resource "aws_iam_group_policy" "engineering_readonly" {
  name  = "ino-engineering-readonly-policy"
  group = aws_iam_group.engineering.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ec2:DescribeInstances",
        "cloudwatch:GetMetricData",
        "cloudwatch:ListMetrics",
        "logs:DescribeLogGroups",
        "logs:GetLogEvents"
      ]
      Resource = "*"
    }]
  })
}

resource "aws_iam_group_policy" "platform_engineering_policy" {
  name  = "ino-platform-engineering-policy"
  group = aws_iam_group.platform_engineering.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ec2:*",
        "rds:*",
        "route53:*",
        "ssm:*",
        "cloudwatch:*",
        "iam:Get*",
        "iam:List*"
      ]
      Resource = "*"
    }]
  })
}

resource "aws_iam_group_policy" "security_readonly_policy" {
  name  = "ino-security-readonly-policy"
  group = aws_iam_group.security.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = [
        "ec2:Describe*",
        "iam:Get*",
        "iam:List*",
        "logs:DescribeLogGroups",
        "logs:GetLogEvents",
        "cloudwatch:GetMetricData"
      ]
      Resource = "*"
    }]
  })
}
resource "aws_iam_role_policy" "k3s_ssm_db_secret" {
  name = "cs3-k3s-read-db-password"
  role = aws_iam_role.k3s_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ssm:GetParameter"]
      Resource = "arn:aws:ssm:${var.aws_region}:*:parameter/innovatech/cs3/db_password"
    }]
  })
}

resource "aws_iam_role_policy" "k3s_ses_send_email" {
  name = "cs3-k3s-ses-send-email"
  role = aws_iam_role.k3s_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ses:SendEmail", "ses:SendRawEmail"]
      Resource = "*"
      Condition = {
        StringEquals = {
          "aws:RequestedRegion" = var.aws_region
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "k3s_lifecycle_iam" {
  name = "cs3-k3s-lifecycle-iam"
  role = aws_iam_role.k3s_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["iam:GetUser"]
        Resource = "arn:aws:iam::*:user/*"
      },
      {
        Effect = "Allow"
        Action = [
          "iam:CreateUser",
          "iam:DeleteUser",
          "iam:DeleteLoginProfile",
          "iam:TagUser",
          "iam:ListGroupsForUser",
          "iam:AddUserToGroup",
          "iam:RemoveUserFromGroup",
          "iam:ListAccessKeys",
          "iam:UpdateAccessKey",
          "iam:DeleteAccessKey"
        ]
        Resource = [
          "arn:aws:iam::*:user/innovatech/*",
          "arn:aws:iam::*:group/innovatech/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "ec2:DescribeInstances",
          "ec2:DescribeSubnets",
          "ec2:DescribeSecurityGroups",
          "ssm:SendCommand"
        ]
        Resource = "*"
      }
    ]
  })
}
