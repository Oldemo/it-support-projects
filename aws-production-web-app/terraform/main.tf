# Production-ready web app lab: EC2 app tier + private RDS PostgreSQL.
# Own implementation for portfolio purposes; see ../README.md for the design.

terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_availability_zones" "available" {
  state = "available"
}

data "aws_ami" "amazon_linux_2023" {
  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}

locals {
  common_tags = {
    Project   = var.project_name
    ManagedBy = "terraform"
    Purpose   = "portfolio-lab"
  }
}

# ---------------------------------------------------------------------------
# Network: public subnet for the app, private subnets for the database
# ---------------------------------------------------------------------------

resource "aws_vpc" "main" {
  cidr_block           = "10.20.0.0/16"
  enable_dns_hostnames = true

  tags = merge(local.common_tags, { Name = "${var.project_name}-vpc" })
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = merge(local.common_tags, { Name = "${var.project_name}-igw" })
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.20.1.0/24"
  availability_zone       = data.aws_availability_zones.available.names[0]
  map_public_ip_on_launch = true

  tags = merge(local.common_tags, { Name = "${var.project_name}-public" })
}

# RDS subnet groups need subnets in at least two AZs, even single-AZ.
resource "aws_subnet" "private" {
  count = 2

  vpc_id            = aws_vpc.main.id
  cidr_block        = "10.20.${10 + count.index}.0/24"
  availability_zone = data.aws_availability_zones.available.names[count.index]

  tags = merge(local.common_tags, { Name = "${var.project_name}-private-${count.index + 1}" })
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = merge(local.common_tags, { Name = "${var.project_name}-public-rt" })
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# Private subnets get no internet route: the database tier is unreachable
# from outside the VPC by design, not just by security group.

# ---------------------------------------------------------------------------
# Security groups
# ---------------------------------------------------------------------------

resource "aws_security_group" "app" {
  name        = "${var.project_name}-app"
  description = "App tier: HTTP from anywhere, SSH from the operator only"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "HTTP"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    description = "SSH from operator"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.operator_ssh_cidr]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.common_tags, { Name = "${var.project_name}-app-sg" })
}

resource "aws_security_group" "db" {
  name        = "${var.project_name}-db"
  description = "Database tier: PostgreSQL from the app tier only"
  vpc_id      = aws_vpc.main.id

  ingress {
    description     = "PostgreSQL from app tier"
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.app.id]
  }

  tags = merge(local.common_tags, { Name = "${var.project_name}-db-sg" })
}

# ---------------------------------------------------------------------------
# Database (private) and its credentials in Secrets Manager
# ---------------------------------------------------------------------------

resource "aws_db_subnet_group" "notes" {
  name       = "${var.project_name}-db-subnets"
  subnet_ids = aws_subnet.private[*].id

  tags = local.common_tags
}

resource "aws_db_instance" "notes" {
  identifier             = "${var.project_name}-postgres"
  engine                 = "postgres"
  engine_version         = "16"
  instance_class         = var.db_instance_class
  allocated_storage      = 20
  db_name                = var.db_name
  username               = var.db_username
  password               = var.db_password
  db_subnet_group_name   = aws_db_subnet_group.notes.name
  vpc_security_group_ids = [aws_security_group.db.id]
  publicly_accessible    = false
  multi_az               = false # lab cost control; Multi-AZ in production
  skip_final_snapshot    = true  # lab only; take snapshots in production

  tags = local.common_tags
}

resource "aws_secretsmanager_secret" "db" {
  name        = "${var.project_name}/db-credentials"
  description = "PostgreSQL credentials for the notes lab app"

  tags = local.common_tags
}

resource "aws_secretsmanager_secret_version" "db" {
  secret_id = aws_secretsmanager_secret.db.id
  secret_string = jsonencode({
    host     = aws_db_instance.notes.address
    port     = 5432
    dbname   = var.db_name
    username = var.db_username
    password = var.db_password
  })
}

# ---------------------------------------------------------------------------
# IAM: the instance may read exactly one secret, nothing else
# ---------------------------------------------------------------------------

resource "aws_iam_role" "app" {
  name = "${var.project_name}-app-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })

  tags = local.common_tags
}

resource "aws_iam_role_policy" "read_db_secret" {
  name = "read-db-secret-only"
  role = aws_iam_role.app.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = [aws_secretsmanager_secret.db.arn]
    }]
  })
}

resource "aws_iam_instance_profile" "app" {
  name = "${var.project_name}-app-profile"
  role = aws_iam_role.app.name
}

# ---------------------------------------------------------------------------
# App instance
# ---------------------------------------------------------------------------

locals {
  # App source ships with the instance via user data, base64-encoded so the
  # bootstrap script never has to quote Python. Single source of truth stays
  # in ../app/.
  app_py_b64       = base64encode(file("${path.module}/../app/app.py"))
  requirements_b64 = base64encode(file("${path.module}/../app/requirements.txt"))

  user_data = <<-EOT
    #!/bin/bash
    set -euo pipefail
    dnf install -y python3-pip nginx
    mkdir -p /opt/notes-app
    echo '${local.app_py_b64}' | base64 -d > /opt/notes-app/app.py
    echo '${local.requirements_b64}' | base64 -d > /opt/notes-app/requirements.txt
    pip3 install -r /opt/notes-app/requirements.txt

    cat > /etc/systemd/system/notes-app.service <<'UNIT'
    [Unit]
    Description=Notes lab app
    After=network-online.target
    Wants=network-online.target

    [Service]
    WorkingDirectory=/opt/notes-app
    Environment=DB_SECRET_ID=${aws_secretsmanager_secret.db.name}
    Environment=AWS_REGION=${var.aws_region}
    ExecStart=/usr/bin/python3 /opt/notes-app/app.py
    Restart=on-failure
    RestartSec=5
    User=nobody

    [Install]
    WantedBy=multi-user.target
    UNIT

    cat > /etc/nginx/conf.d/notes-app.conf <<'NGINX'
    server {
        listen 80;
        location / {
            proxy_pass http://127.0.0.1:5000;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
        }
    }
    NGINX

    systemctl daemon-reload
    systemctl enable --now notes-app nginx
  EOT
}

resource "aws_instance" "app" {
  ami                    = data.aws_ami.amazon_linux_2023.id
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.app.id]
  iam_instance_profile   = aws_iam_instance_profile.app.name
  user_data              = local.user_data

  # Require IMDSv2 so a stray SSRF cannot steal instance credentials easily.
  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  tags = merge(local.common_tags, { Name = "${var.project_name}-app" })
}

resource "aws_eip" "app" {
  instance = aws_instance.app.id
  domain   = "vpc"

  tags = merge(local.common_tags, { Name = "${var.project_name}-eip" })
}
