# CloudTrail Troubleshooting & Incident Playbook

How I'd work the tickets and alarms this lab produces, in the order I'd
actually check things.

## "Who changed this?" — reconstructing an event

1. **Narrow the window.** Get the approximate time and the resource from the
   ticket. Vague reports ("sometime yesterday") cost hours; a one-hour
   window costs minutes.
2. **Search recent events first.** CloudWatch Logs Insights on the trail's
   log group, or `aws cloudtrail lookup-events` (Event History covers the
   last 90 days of management events). Filter by `eventName` (e.g.
   `AttachUserPolicy`), `userIdentity.arn`, or the resource name.
3. **Read the five fields that matter:** `eventTime`, `userIdentity`
   (who — user, assumed role, or root), `sourceIPAddress` (from where —
   does it match the person's usual network?), `requestParameters` (what
   exactly changed), and `errorCode` (did it even succeed?).
4. **Check what happened around it.** Same actor, ±30 minutes: sign-in
   (`ConsoleLogin`, was MFA used?), other permission changes, denied calls
   before the success (probing looks like several `AccessDenied` then a win).
5. **Go to the S3 archive for older or disputed events** and verify log file
   integrity with `aws cloudtrail validate-logs` before presenting findings.
6. **Write it up like a ticket:** actor, action, time (with timezone),
   source IP, business justification or "none found", and the fix applied.

## Alarm-by-alarm first response

| Alarm | First checks | Likely benign cause |
|---|---|---|
| Root account use | Was it the account owner doing a root-only task (billing, closing account)? Source IP familiar? | Owner forgot to use their IAM user — coach, don't just close |
| Sign-in without MFA | Which user, success or failure, source IP vs. their normal location | New hire not yet enrolled in MFA — enroll, then verify |
| IAM policy changes | Who attached what to whom; does a change ticket/approval exist? | Approved onboarding — link the ticket and close |
| Trail tampering | Treat as incident until proven otherwise; check who and whether logging actually stopped | Admin migrating trails — confirm the replacement trail is logging |
| Denied API calls | Same actor repeatedly? Which actions? New app deployment with wrong permissions? | Broken automation or a user missing one permission — fix the policy, not the alarm |

## "The alarm fired but I can't find the event"

- **Timezone mismatch** is the usual culprit: CloudTrail records UTC;
  tickets are usually local time. Convert before concluding anything.
- **Delivery delay:** CloudTrail typically delivers within ~5–15 minutes.
  An event from two minutes ago may simply not have landed yet.
- **Wrong region view:** the trail is multi-region, but console searches
  default to one region. Global events (IAM, sign-in) land in the trail's
  home region.
- **Data events vs. management events:** this lab records management events
  (control plane). Reading an S3 object or invoking a Lambda is a *data*
  event and won't appear unless data-event logging is enabled — know which
  one your ticket is asking about before searching.

## "No events are arriving at all"

1. `aws cloudtrail get-trail-status` — is `IsLogging` true? Any delivery error?
2. Bucket policy: CloudTrail needs `s3:GetBucketAcl` and `s3:PutObject`
   with `bucket-owner-full-control`; a changed policy silently breaks delivery.
3. KMS key policy: if the key was disabled or its policy edited, encrypted
   delivery fails — check the key state and the encryption-context condition.
4. CloudWatch role: the trail assumes an IAM role to write logs; if that
   role's policy lost `logs:PutLogEvents` on the log group, S3 delivery
   still works but alarms go quiet — the most dangerous failure mode,
   because everything *looks* fine.

## Escalate when

- Root use or trail tampering has no approved explanation.
- A departed employee/contractor identity is active.
- Denied calls from an unfamiliar IP precede a successful permission change.
- Log validation fails — treat the archive as evidence and hand to security.
