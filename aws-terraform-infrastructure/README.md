# Multi-Tenant AWS Infrastructure with Terraform

My own implementation of a multi-tenant government-services style architecture, built as a learning project following The Cloud Bootcamp DevOps program. Each tenant (for example, a state agency) gets an isolated application stack from one reusable Terraform module, so adding a tenant is a small configuration change instead of new copy-pasted infrastructure.

## Architecture
- One reusable `tenant_stack` module instantiated per tenant with `for_each`
- Per tenant: EC2 application instance, security group (HTTP/HTTPS in, restricted SSH), S3 bucket for documents, DynamoDB table for records, IAM role/instance profile with least-privilege access to only that tenant's bucket and table
- Shared: VPC with public/private subnets across two AZs, internet gateway, route tables
- Tagging standard on every resource (Project, Tenant, Environment, Owner) for cost and support visibility
- Remote-state ready: S3 backend with DynamoDB locking is documented in `envs/dev/backend.tf.example` (copy to `backend.tf` and fill in your bucket)

## Layout
```
modules/tenant_stack/   reusable per-tenant module
envs/dev/               example environment wiring tenants together
```

## Usage
```bash
cd envs/dev
cp terraform.tfvars.example terraform.tfvars   # edit tenants, region, key pair
terraform init
terraform plan
terraform apply
```

## Design decisions
- `for_each` over a tenant map keeps tenant stacks identical and reviewable; drift between tenants is impossible by construction.
- IAM policies are scoped to each tenant's own S3 bucket and DynamoDB table ARNs — one tenant cannot read another tenant's data.
- SSH is restricted to an operator CIDR variable, never `0.0.0.0/0`.
- Outputs expose each tenant's instance IP, bucket, and table for support handoff.

## Skills demonstrated
Terraform modules, `for_each`, variables/outputs, AWS VPC/EC2/S3/DynamoDB/IAM, least-privilege policies, tagging, remote state.
