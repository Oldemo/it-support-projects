# "Access denied" — Tier 1 troubleshooting playbook

The AWS version of the most common help-desk ticket there is. Work it in
order; each step rules out a whole category before you touch any policy.

## 1. Who is actually asking?

```bash
aws sts get-caller-identity
```

Confirms the account, and whether the caller is a user or an assumed role
(the ARN contains `assumed-role/<role>/<session>`). Half of all "my access
broke" tickets are the wrong profile, wrong account, or an expired session.

## 2. Is MFA in the session?

Sessions without MFA hit the `require-mfa` deny policy in this lab. Symptoms:
MFA self-service works, everything else returns `AccessDenied` with an
explicit-deny message. Fix is `aws sts get-session-token` with the MFA
serial number and code — not a policy edit.

## 3. Explicit deny vs. implicit deny

- **Explicit deny** ("explicit deny in an identity-based policy"): something
  actively said no — the MFA gate, a permission boundary, or an SCP. Find
  that statement; adding more Allow policies will never override it.
- **Implicit deny** ("no identity-based policy allows..."): nothing granted
  it. Check group membership first, then the policies on those groups/roles.

## 4. Group membership before policy archaeology

```bash
aws iam list-groups-for-user --user-name <user>
aws iam list-attached-group-policies --group-name <group>
```

In this design, people only get access through groups. If the group is
missing, the fix is membership (auditable, reversible), not a new policy
attached to the user.

## 5. Role assumption failures

`aws sts assume-role` failing usually means one of:
- The caller lacks `sts:AssumeRole` on that role ARN (identity policy side).
- The role's trust policy does not allow this principal (resource side) —
  both sides must say yes.
- MFA condition in the trust policy not satisfied by the current session.
- Session duration requested exceeds the role's `max_session_duration`
  (1 hour for `support-operator` here).

## 6. Condition keys quietly not matching

Tag conditions (`aws:ResourceTag/SupportManaged=true`) fail closed when the
tag is absent or misspelled. Check the instance's actual tags before
assuming the policy is wrong:

```bash
aws ec2 describe-tags --filters Name=resource-id,Values=<instance-id>
```

## 7. Workload has no credentials at all

On EC2, "Unable to locate credentials" with a role attached usually means
the instance profile is missing or IMDS is blocked. Check
`aws ec2 describe-instances` for `IamInstanceProfile`, and never "fix" it by
copying access keys onto the instance — that undoes the whole design.

## Escalation note for the ticket

Record: caller identity ARN, exact error text, explicit vs. implicit deny,
group memberships checked, and whether MFA was present. That turns a vague
"access denied" into something Tier 2 can act on without re-asking.
