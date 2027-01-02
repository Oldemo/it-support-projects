# Olumide Boyowa — IT Support Projects

Help Desk / IT Support Analyst based in Dallas–Fort Worth, TX (remote US). Tier 1 support experience with Freshservice (15–20 tickets/day, 30–60 minute resolution vs 1–2 hour SLA), Microsoft 365, Active Directory, MFA, Windows 11, and macOS support. CompTIA A+, Network+, Security+, Server+; ITIL Foundation; M.S. Information Technology Management (WGU).

- LinkedIn: https://linkedin.com/in/olumide-boyowa-ob
- Medium: https://medium.com/@oluboyowa
- Email: oluboyowa@gmail.com

## Projects
| Project | What it shows | Status |
|---|---|---|
| [AWS Infrastructure with Terraform](aws-terraform-infrastructure/) | Modular, multi-environment AWS infrastructure as code (EC2, S3, VPC, IAM, CloudWatch, CloudTrail, Route 53, Auto Scaling) | Completed lab, documented on Medium |
| [AWS IAM Migration Automation](aws-iam-migration-automation/) | Automated migration/management of 100 IAM users in a lab scenario | Completed lab, documented on Medium |
| [Production-Ready Web App on AWS](aws-production-web-app/) | EC2 + nginx/Flask app, private RDS PostgreSQL, IAM role + Secrets Manager, Terraform, health/negative connectivity checks | Completed lab (own implementation) |
| [AWS IAM Roles vs. Users vs. Policies](aws-iam-roles-vs-users-policies/) | Least-privilege identity design: group-based access, MFA gate, assumable 1-hour operator role, keyless EC2 workload role, Python policy audit + tests | Completed lab (own implementation) |
| [AWS Security with CloudTrail](aws-security-cloudtrail/) | Multi-region audit trail, KMS-encrypted S3 archive with log validation, CloudWatch metric-filter alarms (root use, no-MFA sign-in, IAM changes, trail tampering, denied calls), Python event-triage script + tests | Completed lab (own implementation) |
| [LinuxOps Help Desk Lab](linuxops-helpdesk-lab/) | Read-only Linux triage toolkit: system health report (load/RAM/disk/failed units), systemd service triage, user/sudo access audit, Python auth-log triage with brute-force detection — Bash + Python, 22 tests | Completed lab (own implementation) |
| [Help Desk Automation Lab](helpdesk-automation-lab/) | Safe Tier 1 automation in Python: ticket triage (classify/prioritize/SLA-risk/duplicate detection), dry-run onboarding checklists with collision-aware usernames and least-privilege groups, daily digest — read-only by design, 19 tests | Completed lab (own implementation) |
| [StreamGuard Alert Lab](streamguard-alert-lab/) | Monitoring that pages only when it matters: Python alert engine (threshold / rate / heartbeat rules, deduplication with cooldown, escalation on repetition, 15 tests) plus the same design in AWS — CloudWatch alarms, log metric filters, composite alarm, SNS, dashboard via Terraform | Completed lab (own implementation) |
| [Docker Help Desk Lab](docker-helpdesk-lab/) | Hardened container + Compose orchestration (pinned image, non-root, read-only rootfs, healthcheck, resource limits, loopback-only port) for a ticket status board, plus a read-only `docker inspect` triage tool (OOM, crash loops, unhealthy, privileged, unpinned images — 13 tests) and a container troubleshooting playbook | Completed lab (own implementation) |
| [AWS MoneySaver Cost Lab](aws-moneysaver-cost-lab/) | Cloud cost waste hunt: read-only Python audit ranking idle EC2/RDS, unattached EBS, old snapshots, unused Elastic IPs and idle load balancers by estimated saving with safe-cleanup guardrails (14 tests), plus AWS Budgets (80/100/forecast alerts) and Cost Anomaly Detection in Terraform | Completed lab (own implementation) |
| [Paperless Document Pipeline](paperless-document-pipeline/) | Paperless office intake on AWS: S3 upload triggers a Lambda that classifies scanned documents (invoice/contract/support attachment/receipt), extracts invoice/ticket numbers and amounts into DynamoDB, and quarantines sensitive, duplicate, or unrecognised documents for human review — SSN-pattern safety override, DLQ + CloudWatch/SNS failure alerts, Terraform, 13 tests | Completed lab (own implementation) |
| [Microsoft 365 + Intune Lab](microsoft-365-intune-lab/) | Entra ID groups/users, Conditional Access MFA (Report-only → On, break-glass excluded), SSPR, shared mailbox, Teams/SharePoint least-privilege permissions, Intune auto-enrollment, Windows compliance baseline, M365 Apps deployment, device restrictions — with screenshots and ticket simulations | Completed lab (trial tenant) |
| [ServiceNow Tier 1 Lab](servicenow-tier1-lab/) | Incident/request workflow, catalog, knowledge, SLAs, dashboard in a personal developer instance | Planned |
| [PowerShell Help Desk Toolkit](powershell-helpdesk-toolkit/) | Documented scripts for common Tier 1 tasks | Planned |

Lab projects are labeled honestly as lab experience, not production.
