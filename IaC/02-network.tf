# ==============================================================================
# FILE: 02-network.tf
# RESPONSIBILITY: 4-Tier Segmented Multi-AZ VPC, Gateways & Route Tables
# ==============================================================================

resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name      = "Main-VPC"
    Component = "network"
  }
}

resource "aws_internet_gateway" "igw" {
  vpc_id = aws_vpc.main.id
  tags = {
    Name      = "Main-IGW"
    Component = "network"
  }
}

resource "aws_eip" "nat_eip" {
  domain = "vpc"
  tags = {
    Name      = "NAT-Gateway-EIP"
    Component = "network"
  }
}

resource "aws_nat_gateway" "nat" {
  allocation_id = aws_eip.nat_eip.id
  subnet_id     = aws_subnet.public_1a.id
  tags = {
    Name      = "Main-NAT-Gateway"
    Component = "network"
  }
  depends_on = [aws_internet_gateway.igw]
}

# Tier 1: Public DMZ (ALB & NAT Gateway)
resource "aws_subnet" "public_1a" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.1.0/24"
  availability_zone       = "eu-central-1a"
  map_public_ip_on_launch = true
  tags = {
    Name      = "Public-Subnet-1a"
    Tier      = "Public-DMZ"
    Component = "network"
  }
}

resource "aws_subnet" "public_1b" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.2.0/24"
  availability_zone       = "eu-central-1b"
  map_public_ip_on_launch = true
  tags = {
    Name      = "Public-Subnet-1b"
    Tier      = "Public-DMZ"
    Component = "network"
  }
}

# Tier 2: Private App (k3s Cluster & Digital Workspaces)
resource "aws_subnet" "private_web_1a" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.10.0/24"
  availability_zone       = "eu-central-1a"
  map_public_ip_on_launch = false
  tags = {
    Name      = "Private-App-Subnet-1a"
    Tier      = "Private-App"
    Component = "network"
  }
}

resource "aws_subnet" "private_web_1b" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.11.0/24"
  availability_zone       = "eu-central-1b"
  map_public_ip_on_launch = false
  tags = {
    Name      = "Private-App-Subnet-1b"
    Tier      = "Private-App"
    Component = "network"
  }
}

# Tier 3: Private Management (Monitoring Server & GitHub Runner)
resource "aws_subnet" "private_mgmt" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.20.0/24"
  availability_zone       = "eu-central-1a"
  map_public_ip_on_launch = false
  tags = {
    Name      = "Private-Mgmt-Subnet-1a"
    Tier      = "Private-Management"
    Component = "network"
  }
}

# Tier 4: Isolated Private Database Subnets (RDS MySQL 8.0)
resource "aws_subnet" "private_db_1a" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.30.0/24"
  availability_zone       = "eu-central-1a"
  map_public_ip_on_launch = false
  tags = {
    Name      = "Private-DB-Subnet-1a"
    Tier      = "Isolated-Database"
    Component = "network"
  }
}

resource "aws_subnet" "private_db_1b" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.0.31.0/24"
  availability_zone       = "eu-central-1b"
  map_public_ip_on_launch = false
  tags = {
    Name      = "Private-DB-Subnet-1b"
    Tier      = "Isolated-Database"
    Component = "network"
  }
}

# Route Tables & Associations
resource "aws_route_table" "public_rt" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.igw.id
  }

  tags = {
    Name      = "Public-Route-Table"
    Component = "network"
  }
}

resource "aws_route_table_association" "public_1a_assoc" {
  subnet_id      = aws_subnet.public_1a.id
  route_table_id = aws_route_table.public_rt.id
}

resource "aws_route_table_association" "public_1b_assoc" {
  subnet_id      = aws_subnet.public_1b.id
  route_table_id = aws_route_table.public_rt.id
}

resource "aws_route_table" "private_rt" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block     = "0.0.0.0/0"
    nat_gateway_id = aws_nat_gateway.nat.id
  }

  tags = {
    Name      = "Private-Route-Table"
    Component = "network"
  }
}

resource "aws_route_table_association" "private_web_1a_assoc" {
  subnet_id      = aws_subnet.private_web_1a.id
  route_table_id = aws_route_table.private_rt.id
}

resource "aws_route_table_association" "private_web_1b_assoc" {
  subnet_id      = aws_subnet.private_web_1b.id
  route_table_id = aws_route_table.private_rt.id
}

resource "aws_route_table_association" "private_mgmt_assoc" {
  subnet_id      = aws_subnet.private_mgmt.id
  route_table_id = aws_route_table.private_rt.id
}

resource "aws_route_table" "isolated_db_rt" {
  vpc_id = aws_vpc.main.id
  tags = {
    Name      = "Isolated-DB-Route-Table"
    Component = "network"
  }
}

resource "aws_route_table_association" "db_1a_assoc" {
  subnet_id      = aws_subnet.private_db_1a.id
  route_table_id = aws_route_table.isolated_db_rt.id
}

resource "aws_route_table_association" "db_1b_assoc" {
  subnet_id      = aws_subnet.private_db_1b.id
  route_table_id = aws_route_table.isolated_db_rt.id
}