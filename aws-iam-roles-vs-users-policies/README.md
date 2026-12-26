# AWS IAM Roles vs. Users vs. Policies (Lab)

A least-privilege identity lab that answers a question I get in support work
all the time: *who* is asking, *what* are they allowed to do, and should that
access be permanent or temporary?

Built following The Cloud Bootcamp program ("AWS IAM Roles vs. Users vs.
Policies"), implemented and documented in my own words and code as a personal
lab. This is lab experience, not a production identity system I operated for
an employer. No course text, code, or files are reproduced here.

## The three building blocks, in plain terms

| Building block | What it is | Support-desk analogy |
|---|---|---|
| **IAM user** | A named identity for one person, with long-lived credentials | An employee badge that never expires on its own |
| **IAM group** | A collection of users that share attached policies | A department distribution list — join/leave changes access |
| **IAM role** | An identity that is *assumed* for a short session; no permanent password or keys | A temporary visitor pass issued at the front desk |
| **Policy** | A JSON document listing allowed/denied actions on resources | The written rulebook the badge/pass is checked against |

Rule of thumb this lab demonstrates: **people get group membership, workloads
get roles, and policies do the actual granting.** Nobody gets a hand-written
policy attached directly to their user, and no workload stores an access key.

## Architecture

```
PEOPLE (long-lived identity, short-lived sessions)
  lab user ──member of──> group: helpdesk-readonly
                              ├─ policy: read-only diagnostics (Describe/List/Get*)
                              └─ policy: deny everything unless MFA is present
  lab user ──member of──> group: helpdesk-operators
                              └─ may assume ──> role: support-operator (MFA required,
                                                 1-hour session, tagged EC2 start/stop only)

WORKLOADS (no stored keys at all)
  EC2 instance ──assumes──> role: report-reader
                              └─ policy: s3:GetObject on ONE bucket's reports/ prefix only
```

- **Groups, not per-user policies.** Moving someone between teams is a group
  change, which is auditable and reversible — the same reason Active Directory
  support uses security groups instead of editing individual accounts.
- **MFA gate.** The `require-mfa` policy denies every action except the few
  needed to enroll/check an MFA device when the session is not MFA-authenticated.
  A stolen password alone is therefore close to useless.
- **Assumable operator role.** Day-to-day accounts are read-only. Starting or
  stopping an instance requires deliberately assuming `support-operator`,
  which demands MFA, lasts one hour, and only works on instances tagged
  `SupportManaged=true`. Elevation is an event you can find in CloudTrail,
  not a standing permission.
- **Workload role.** The EC2 report reader can read objects under
  `reports/` in one named bucket — not list the account, not read other
  prefixes, not write. It receives temporary credentials automatically;
  there is no access key to leak, rotate, or find in a config file.
- **No access keys are created anywhere in this lab.** Lab users are off by
  default (`create_lab_users = false`); even when enabled, Terraform creates
  no login profile and no keys.

## Layout

```
aws-iam-roles-vs-users-policies/
├── policies/                     # Standalone policy JSON (source of truth)
│   ├── helpdesk-readonly.json
│   ├── require-mfa.json
│   ├── assume-support-operator.json
│   ├── support-operator.json
│   └── report-reader.json
├── terraform/
│   ├── main.tf                   # Groups, roles, policies, optional lab users
│   ├── variables.tf
│   ├── outputs.tf
│   └── terraform.tfvars.example
├── scripts/
│   └── policy_audit.py           # Flags wildcard actions/resources, missing MFA gate
├── tests/
│   └── test_policy_audit.py
├── docs/
│   └── troubleshooting.md        # "Access denied" playbook, Tier 1 style
└── README.md
```

Terraform loads the JSON files from `policies/` directly, so what you review
in the repo is byte-for-byte what gets attached in AWS.

## Usage

Prerequisites: an AWS account you are allowed to experiment in, Terraform
>= 1.5, Python 3.10+. Never commit real credentials.

```bash
# 1. Audit the policies before touching AWS
python3 scripts/policy_audit.py policies/

# 2. Review the plan (lab users stay off unless you opt in)
cd terraform
cp terraform.tfvars.example terraform.tfvars   # set reports_bucket_name
terraform init
terraform plan
terraform apply
```

### Verification checklist

1. `python3 scripts/policy_audit.py policies/` exits clean: no `Action: "*"`,
   no bare `Resource: "*"` on data-plane actions, MFA gate present.
2. In the IAM console, confirm policies are attached to **groups and roles
   only** — open any lab user and check "Permissions" shows group inheritance,
   nothing direct.
3. Negative test: with a read-only session, `aws ec2 stop-instances` must
   return `UnauthorizedOperation`. Then assume `support-operator` with MFA
   and confirm the same call works only on a `SupportManaged=true` instance.
4. Negative test: sign in without MFA (lab user) and confirm everything
   except MFA self-service is denied.
5. On an EC2 instance with the `report-reader` profile, confirm
   `aws s3 cp s3://<bucket>/reports/...` works and `aws s3 ls` on another
   bucket is denied — with no `~/.aws/credentials` file present.

### Cleanup

```bash
cd terraform && terraform destroy
```

IAM groups/roles/policies do not bill, but leaving assumable roles in a real
account is exactly the kind of standing access this lab argues against.

## Design decisions

| Decision | Why |
|---|---|
| Policies as standalone JSON files | Reviewable in a pull request; the audit script and Terraform read the same files |
| Read-only by default, elevation by role assumption | Mirrors help-desk reality: diagnose first, change things deliberately |
| Tag condition (`SupportManaged=true`) on EC2 start/stop | Scopes power to instances the support team owns, not the whole account |
| MFA required in the trust policy *and* a deny-without-MFA policy | Defense in depth: even a mis-attached policy cannot bypass the MFA gate |
| Lab users off by default, no keys ever | The lab should be safe to `terraform apply` in a sandbox account |

## What I would change for production

- Replace IAM users with IAM Identity Center (SSO) federation from the
  company IdP; keep groups/roles/policies, drop long-lived human credentials.
- Permission boundaries on roles so even an admin cannot widen them past a ceiling.
- Access Analyzer policy checks and unused-access findings in CI.
- CloudTrail alerting on `AssumeRole` for `support-operator` outside business hours.

## Skills demonstrated

AWS IAM users/groups/roles/policies, least-privilege policy authoring
(resource scoping, tag conditions, MFA conditions), role assumption and
temporary credentials, Terraform, Python policy auditing with unit tests, and
support-style access-denied troubleshooting.

## Honest framing

Personal lab built to practice identity fundamentals I use in help-desk work
(account lockouts, MFA, group-based access) in their AWS form. The policies
are small on purpose: each one is something I can explain line by line.
