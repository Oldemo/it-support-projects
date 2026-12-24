variable "tenant_name" {
  description = "Short tenant identifier, e.g. texas"
  type        = string
}
variable "environment" { type = string }
variable "vpc_id" { type = string }
variable "subnet_id" { type = string }
variable "ami_id" { type = string }
variable "instance_type" {
  type    = string
  default = "t3.micro"
}
variable "key_name" {
  description = "EC2 key pair name, or null for no SSH key"
  type        = string
  default     = null
}
variable "operator_cidr" {
  description = "CIDR allowed SSH access, e.g. 203.0.113.10/32"
  type        = string
}
variable "tags" {
  type    = map(string)
  default = {}
}
