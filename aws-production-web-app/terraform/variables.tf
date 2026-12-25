variable "aws_region" {
  description = "AWS region for the lab stack"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Name prefix applied to lab resources"
  type        = string
  default     = "notes-lab"
}

variable "operator_ssh_cidr" {
  description = "Your public IP as a /32, the only source allowed to SSH"
  type        = string

  validation {
    condition     = can(cidrhost(var.operator_ssh_cidr, 0)) && endswith(var.operator_ssh_cidr, "/32")
    error_message = "operator_ssh_cidr must be a single-host CIDR like 203.0.113.10/32."
  }
}

variable "instance_type" {
  description = "EC2 instance type for the app tier"
  type        = string
  default     = "t3.micro"
}

variable "db_instance_class" {
  description = "RDS instance class"
  type        = string
  default     = "db.t3.micro"
}

variable "db_name" {
  description = "PostgreSQL database name"
  type        = string
  default     = "notesdb"
}

variable "db_username" {
  description = "PostgreSQL master username"
  type        = string
  default     = "notesadmin"
}

variable "db_password" {
  description = "PostgreSQL master password (supply via terraform.tfvars, never commit)"
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.db_password) >= 12
    error_message = "db_password must be at least 12 characters."
  }
}
