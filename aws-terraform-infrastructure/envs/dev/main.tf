terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.0" }
  }
}

provider "aws" { region = var.region }

data "aws_availability_zones" "available" { state = "available" }
data "aws_ami" "amazon_linux" {
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}

resource "aws_vpc" "main" {
  cidr_block           = "10.20.0.0/16"
  enable_dns_hostnames = true
  tags                 = { Name = "tenant-platform-${var.environment}" }
}

resource "aws_internet_gateway" "main" { vpc_id = aws_vpc.main.id }

resource "aws_subnet" "public" {
  count                   = 2
  vpc_id                  = aws_vpc.main.id
  cidr_block              = cidrsubnet(aws_vpc.main.cidr_block, 8, count.index)
  availability_zone       = data.aws_availability_zones.available.names[count.index]
  map_public_ip_on_launch = true
  tags                    = { Name = "public-${count.index}" }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id
  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }
}

resource "aws_route_table_association" "public" {
  count          = length(aws_subnet.public)
  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

module "tenant" {
  source   = "../../modules/tenant_stack"
  for_each = var.tenants

  tenant_name   = each.key
  environment   = var.environment
  vpc_id        = aws_vpc.main.id
  subnet_id     = aws_subnet.public[0].id
  ami_id        = data.aws_ami.amazon_linux.id
  instance_type = each.value.instance_type
  key_name      = var.key_name
  operator_cidr = var.operator_cidr
  tags          = { Project = "tenant-platform", Owner = "olumide-boyowa" }
}

output "tenants" {
  value = { for name, stack in module.tenant : name => {
    ip     = stack.instance_public_ip
    bucket = stack.documents_bucket
    table  = stack.records_table
  } }
}
