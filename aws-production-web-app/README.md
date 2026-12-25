# Production-Ready Web App on AWS (Lab)

A small notes web application running on Amazon EC2 with a private Amazon RDS
PostgreSQL database. The point of this lab is not the app itself — it is the
support-relevant plumbing around it: network segmentation, IAM roles instead
of stored keys, secrets fetched at runtime, health checks, and knowing how to
prove the database is *not* reachable from the internet.

Built following The Cloud Bootcamp program, implemented and documented in my
own words and code as a personal lab. This is lab experience, not a production
deployment I operated for an employer.

## Architecture

```
Browser
   |
   | HTTP (port 80)
   v
Elastic IP --> EC2 (Amazon Linux 2023, public subnet)
                  |  Flask app under systemd, nginx reverse proxy
                  |
                  | 1. IAM instance role -> Secrets Manager
                  |    (read exactly one secret: DB credentials)
                  |
                  | 2. PostgreSQL (port 5432, private subnets only)
                  v
               RDS PostgreSQL (public access: off)
```

- **Network:** One VPC (`10.20.0.0/16`), one public subnet for the app tier
  with an internet gateway, and two private subnets in different Availability
  Zones for the RDS subnet group (RDS requires at least two AZs in the group,
  even for a single-AZ instance).
- **Compute:** One EC2 instance with an Elastic IP, so the public address
  survives stop/start. The app security group allows HTTP from anywhere and
  SSH only from a single operator IP supplied as a variable.
- **Identity:** An IAM role attached to the instance. Its only data-plane
  permission is `secretsmanager:GetSecretValue` on the one secret this stack
  creates. No AWS access keys exist on the instance.
- **Secrets:** Database credentials live in AWS Secrets Manager and are fetched
  by the app at startup. Nothing secret is committed to this repo; the DB
  password is a sensitive Terraform variable supplied at apply time.
- **Data:** RDS PostgreSQL with `publicly_accessible = false`. Its security
  group accepts port 5432 only from the app tier's security group (a group
  reference, not a CIDR), so the rule follows the app wherever it is replaced.

## Design decisions

| Decision | Why |
|---|---|
| Security-group-to-security-group rule for RDS | The database trusts "the app tier," not an IP range that goes stale |
| IAM role + Secrets Manager | Mirrors how support should want credentials handled: temporary, scoped, rotatable, never in code or on disk |
| Elastic IP on a single instance | Stable address for a lab without paying for a load balancer; the trade-off is documented below |
| systemd service + nginx | App restarts on boot/crash; nginx owns port 80 so the app runs unprivileged on 127.0.0.1:5000 |
| `/health` endpoint that checks the DB | A health check that only says "process is up" hides the most common failure (database unreachable) |
| Single-AZ, small instance classes | Lab cost control; see "What I would change for production" |

## Layout

```
aws-production-web-app/
├── app/
│   ├── app.py              # Flask notes app (health, list, add)
│   └── requirements.txt
├── terraform/
│   ├── main.tf             # VPC, EC2, RDS, IAM, Secrets Manager
│   ├── variables.tf
│   ├── outputs.tf
│   └── terraform.tfvars.example
├── docs/
│   └── troubleshooting.md  # Support-style checks for common failures
└── README.md
```

## Usage

Prerequisites: an AWS account, Terraform >= 1.5, and AWS credentials configured
for the CLI (never commit them).

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars: set operator_ssh_cidr to YOUR public IP /32,
# and set a strong db_password. terraform.tfvars is git-ignored.
terraform init
terraform plan
terraform apply
```

Terraform outputs the app URL and the RDS endpoint. First boot takes a few
minutes while the instance installs packages and starts the service.

### Verification checklist

1. `curl http://<elastic-ip>/health` returns `{"status": "ok", "database": "reachable"}`.
2. Add a note in the browser, restart the instance, confirm the note is still
   there (data lives in RDS, not on the instance).
3. Negative test: from your laptop, `nc -vz <rds-endpoint> 5432` must fail —
   the database has no public route and no public access.
4. On the instance, confirm there are no stored AWS keys
   (`ls ~/.aws` should not exist) and that the app still reads its secret.

### Cleanup (cost awareness)

```bash
terraform destroy
```

An unattached Elastic IP bills hourly, and a stopped RDS instance still bills
for storage, so destroy the stack when the lab session ends rather than just
stopping things.

## What I would change for production

- Application Load Balancer + Auto Scaling group across AZs instead of one
  instance with an Elastic IP; HTTPS with ACM instead of plain HTTP.
- Multi-AZ RDS with automated backups and a tested restore.
- Secrets rotation enabled on the database secret.
- CloudWatch alarms on the `/health` check and RDS connections, with logs
  shipped off the instance.
- Private subnets for the app tier too, with NAT or VPC endpoints for egress.

## Skills demonstrated

AWS VPC/subnet design, security groups, EC2 + Elastic IP, RDS PostgreSQL,
IAM roles and least-privilege policies, AWS Secrets Manager, Terraform,
Linux service management (systemd, nginx), Python/Flask, and support-style
verification (health checks, persistence checks, negative connectivity tests).

## Honest framing

Personal lab built to practice cloud-support fundamentals. The application is
intentionally tiny; the networking, identity, and secrets design around it is
the substance I can walk through in an interview.
