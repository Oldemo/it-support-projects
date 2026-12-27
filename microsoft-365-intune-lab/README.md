# Microsoft 365 + Intune Administration Lab

Hands-on lab building a Microsoft 365 tenant for **Lone Star Logistics**, a fictional
25-person Dallas company, the way a Tier 1 help desk / IT support analyst would meet it
day to day: identity and MFA, shared mailboxes, Teams/SharePoint permissions, and
Intune device management.

> **Honest framing:** this is lab experience in a Microsoft 365 E5 trial tenant
> (built December 2026), not production administration. It complements my production
> Tier 1 experience supporting Microsoft 365 / Outlook, Active Directory, and MFA in
> Freshservice (15–20 tickets/day).

## Architecture at a glance

```
Entra ID (identity)
├── Security groups: SG-AllStaff · SG-HelpDesk · SG-HR · SG-Sales
├── 6 test users + break-glass admin (excluded from MFA policy)
├── Self-service password reset (SSPR) — enabled for All
└── Conditional Access: CA001-Require-MFA-AllUsers = On
    (Security Defaults disabled first, as Microsoft requires)

Microsoft 365 workloads
├── Shared mailbox: IT Support (Read + Send-as for help desk members)
├── Microsoft 365 group "Lone Star Logistics – All Staff"
│   ├── Teams team (auto-created with the group)
│   └── SharePoint site
│       └── Documents/HR Private — unique permissions:
│           Owners (Full Control) + SG-HR (Edit) only

Intune (endpoint management)
├── Windows automatic enrollment: MDM user scope = All
├── Compliance: WIN-Compliance-Baseline → SG-AllStaff
│   BitLocker · Secure Boot · code integrity · firewall ·
│   Defender antivirus + up-to-date intelligence · min OS 10.0.22000 (Windows 11)
├── Apps: Microsoft 365 Apps (64-bit, Current Channel) — Required → SG-AllStaff
└── Configuration: WIN-Device-Restrictions → SG-AllStaff
    Removable disks: deny write access · device lock after 5 min inactivity
```

## Session 1 — Identity, MFA, Conditional Access

- Created four security groups (`SG-AllStaff`, `SG-HelpDesk`, `SG-HR`, `SG-Sales`),
  six test users, and a break-glass admin account.
- Deliberately left per-user MFA disabled — MFA is enforced centrally by
  Conditional Access instead, which is the modern approach.
- Enabled self-service password reset for all users.
- Built `CA001-Require-MFA-AllUsers` in **Report-only** first, with the break-glass
  admin excluded, then tested with a pilot user: reset the test user's password as
  admin, signed in via a private window, and completed Microsoft Authenticator
  registration when prompted.
- Disabled Security Defaults (required before Conditional Access can enforce),
  then flipped CA001 from Report-only to **On** and verified it in the policy list.

Screenshots: [security groups](screenshots/01-security-groups.png) ·
[test users](screenshots/02-test-users.png) ·
[break-glass](screenshots/03-users-breakglass.png) ·
[per-user MFA disabled](screenshots/04-per-user-mfa-disabled.png) ·
[SSPR](screenshots/05-sspr-all.png) ·
[CA Report-only](screenshots/06-conditional-access-report-only.png) ·
[MFA registration](screenshots/07-mfa-registration.png) ·
[Authenticator added](screenshots/08-authenticator-added.png) ·
[CA policy On](screenshots/09-conditional-access-on.png)

## Session 2 — Shared mailbox, Teams, SharePoint permissions

- Created the **IT Support** shared mailbox with Read and Send-as for help desk
  members — no extra license needed for a shared mailbox.
- Created the **Lone Star Logistics – All Staff** Microsoft 365 group, which
  auto-provisioned the Teams team and SharePoint site.
- Least-privilege test: created `Documents/HR Private`, stopped permission
  inheritance, removed the inherited Members (Edit) and Visitors (View) access,
  and granted **SG-HR Edit** only. Final state: Owners Full Control + SG-HR Edit.
  Also reset the folder sharing link to "only people added to the folder" after
  noticing it had widened to org-wide.

Screenshots: [shared mailbox](screenshots/10-shared-mailbox.png) ·
[group created](screenshots/11-m365-group-created.png) ·
[SharePoint site](screenshots/12-sharepoint-site.png) ·
[HR Private permissions](screenshots/13-hr-private-permissions.png)

## Session 3 — Intune enrollment, compliance, apps, configuration

- Set Windows **automatic enrollment** MDM user scope to **All** (WIP/MAM left off).
- Created compliance policy **`WIN-Compliance-Baseline`** for Windows 10 and later,
  assigned to `SG-AllStaff`: require BitLocker, Secure Boot, code integrity,
  firewall, antivirus, and Defender with up-to-date security intelligence;
  minimum OS version `10.0.22000` (Windows 11 baseline). Noncompliant devices are
  marked immediately. Left "require compliance from Configuration Manager"
  not configured — this tenant doesn't use ConfigMgr, and requiring it would fail
  every device.
- Deployed **Microsoft 365 Apps** (8 core apps, 64-bit, Office Open XML default
  format, Current Channel, latest version, remove other versions) as a
  **Required** install for `SG-AllStaff`.
- Created configuration profile **`WIN-Device-Restrictions`** (Settings catalog):
  removable disks deny write access (data-loss prevention) and device lock after
  5 minutes of inactivity, assigned to `SG-AllStaff`. (A duplicate profile created
  during setup was deleted so only one authoritative profile remains.)

No physical Windows device was enrolled in this trial, so compliance/app dashboards
correctly show 0 devices — the policies are built, assigned, and ready to evaluate
the first enrolled device.

Screenshots: [auto-enrollment](screenshots/14-intune-auto-enrollment.png) ·
[compliance review](screenshots/15-compliance-review.png) ·
[compliance policy live](screenshots/16-compliance-policy-live.png) ·
[M365 Apps configuration](screenshots/17-m365-apps-config.png) ·
[M365 Apps assigned](screenshots/18-m365-apps-assigned.png) ·
[device restrictions](screenshots/19-device-restrictions.png)

## Ticket simulations (how this maps to help desk work)

1. **"I'm locked out / forgot my password."** Verify identity, reset the password in
   the admin center (or point the user to SSPR), confirm they can sign in and that
   MFA registration prompts correctly under CA001. *Done live in Session 1 with the
   pilot test user.*
2. **"New starter needs MFA."** Confirm group membership (`SG-AllStaff`), have them
   sign in, walk through Authenticator registration, verify the default sign-in
   method, and check the sign-in log shows the Conditional Access policy applied.
3. **"HR folder — who can see it?"** Check unique permissions on `HR Private`:
   Owners + `SG-HR` only. Access requests are handled by adding the person to
   `SG-HR` (group-based, auditable, reversible), never by widening the sharing link.
4. **"Shared mailbox not showing in Outlook."** Verify the user has Read/Send-as on
   the IT Support mailbox, allow for automapping delay, or add it manually via
   Account Settings → More Settings → Advanced → Open these additional mailboxes.
5. **"My laptop says noncompliant."** In Intune, open the device → compliance state
   per setting (e.g., BitLocker off, Defender intelligence stale, OS below
   10.0.22000), remediate that setting, then sync the device and re-check.

## Interview walkthrough

Say aloud: *"I built a Microsoft 365 tenant for a fictional 25-person company.
Identity first: security groups, test users, a break-glass admin excluded from
policy, SSPR for everyone, and a Conditional Access policy requiring MFA — tested
in Report-only with a pilot user before turning it On, after disabling Security
Defaults. Then workloads: an IT Support shared mailbox with Send-as, a Microsoft 365
group that provisioned Teams and SharePoint, and an HR folder with unique
permissions so only HR can edit it. Finally Intune: automatic enrollment for all
users, a Windows compliance baseline — BitLocker, Secure Boot, Defender, firewall,
Windows 11 minimum — Microsoft 365 Apps pushed as Required, and a restrictions
profile blocking USB writes and locking devices after five minutes."*

Likely questions:

- **Why Conditional Access instead of per-user MFA?** Central, conditional
  (user/group/device/location), auditable, and it scales; per-user MFA is legacy.
- **Why Report-only first?** See who would be impacted before enforcing — avoids
  locking everyone out; then enforce once the pilot user proves the flow.
- **Why a break-glass account, and why exclude it?** Emergency access if CA or MFA
  breaks; excluded so a policy mistake can't lock out the only admin. It should be
  monitored and rarely used.
- **Shared mailbox vs. licensed user mailbox?** Shared mailboxes need no license
  (under 50 GB), multiple people read/send-as, and access is group/permission based.
- **How do you grant SharePoint access safely?** Through groups, least privilege,
  unique permissions only where needed, and sharing links restricted to people
  already added — exactly the HR Private setup.
- **Compliance vs. configuration policy?** Compliance *evaluates* device health and
  can gate access via Conditional Access; configuration *sets* values on the device.
- **What would you do next?** Enroll a real Windows 11 VM, watch compliance evaluate,
  add a Conditional Access policy requiring a compliant device, Autopilot for
  provisioning, and sign-in/compliance reporting for the help desk.

## Status

Sessions 1–3 complete (December 2026). Trial tenant only; no production data,
no passwords or secrets in this repo.
