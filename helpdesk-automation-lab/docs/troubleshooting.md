# Troubleshooting playbook — Help Desk Automation Lab

How I would work the common failure modes, in the order I would check them.
The guiding rule: automation proposes, a human disposes. When the tool and
the technician disagree, the technician wins and the rule gets reviewed.

## "The ticket got the wrong category or priority"

1. Reproduce with the exact subject/description from the export — keyword
   rules are literal, so "can't log in" and "cannot sign in" are different
   strings. Check which rule matched first; ordering is intentional
   (security before account-access, so "phishing about password reset" is a
   security ticket, not a reset).
2. Decide: missing keyword, or genuinely ambiguous ticket? Add the keyword
   only if it generalizes; one-off wording stays a manual override.
3. Add a unit test with the real (sanitized) wording before changing the
   rule, so the fix cannot silently break another category.
4. Remember the limits: keyword rules cannot judge tone or business impact.
   A VIP flag and multi-user detection help, but a human still scans P1/P2.

## "The SLA state looks wrong"

1. Check timezones first — exports in local time parsed as UTC shift every
   due time by hours. Inputs should carry an offset (`2026-12-29T15:00:00Z`);
   naive timestamps are treated as UTC by design, and that assumption is
   documented rather than hidden.
2. Confirm the priority: SLA state is only as right as the priority feeding
   it. A P4 that should be P2 will look "fine" until it is very late.
3. Wall-clock vs business-hours: this lab uses wall-clock targets. A ticket
   opened Friday evening will "breach" over the weekend — in production I
   would switch to a business-hours calendar before trusting the numbers.

## "Onboarding plan has a warning / wrong groups"

1. Unknown department = the HR export has a value the mapping does not know
   (new department, typo, contractor org). The plan deliberately assigns
   only `SG-AllStaff` and warns instead of guessing — under-provisioning is
   recoverable, over-provisioning is a security incident.
2. Confirm the correct groups with HR/manager, then add the department to
   `DEPARTMENT_GROUPS` with a test. Never hand-edit one plan and move on;
   the next hire in that department would hit the same warning.
3. Username looks wrong? Check accents/hyphens in the HR export and the
   existing-usernames list. A suffix (`psharma2`) means a collision was
   found — verify the existing account is a different person, not a rehire
   who should get their old account back.

## "The script exited 1 — is it broken?"

No. Exit `1` means "attention needed" (breached/at-risk tickets or onboarding
warnings), exit `2` means bad input, exit `0` means healthy. Schedulers
should alert on `1` and page on repeated `2`. If a run produces no output at
all, check the input path and that the export is a JSON list / CSV with the
required columns — the error message names the problem.

## Safety checks before trusting any automation like this in production

- Read-only first: run against exports for a few weeks and compare against
  human triage before any write-back exists.
- Audit trail: log every automated decision with its inputs so overrides can
  be reviewed.
- Kill switch: one flag/config value disables the automation without a code
  deploy.
- Least privilege for the automation's own account, same as for a person.
