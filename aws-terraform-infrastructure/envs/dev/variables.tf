variable "region" {
  type    = string
  default = "us-east-1"
}
variable "environment" {
  type    = string
  default = "dev"
}
variable "key_name" {
  type    = string
  default = null
}
variable "operator_cidr" {
  description = "Your public IP as a /32 for SSH access"
  type        = string
}
variable "tenants" {
  description = "Map of tenant name to settings"
  type = map(object({
    instance_type = optional(string, "t3.micro")
  }))
  default = {
    texas    = {}
    oklahoma = {}
  }
}
