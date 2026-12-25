# Troubleshooting notes (support view)

Checks I would run, in order, for the failures this stack can actually have.

## App URL times out entirely

1. Is the instance running, and does the Elastic IP still point at it?
2. App security group: port 80 open? (SSH rule is separate and IP-restricted.)
3. On the instance: `systemctl status nginx notes-app` and
   `curl -s http://127.0.0.1:5000/health` to split "nginx problem" from
   "app problem."

## /health returns 503, database unreachable

1. RDS instance state in the console (available vs. stopped/modifying).
2. DB security group still references the app security group on port 5432.
3. Secret contents still match the RDS master credentials (a manual password
   change in RDS without updating the secret is the classic cause).
4. From the instance: `nc -vz <rds-endpoint> 5432` — proves network path
   independently of the app.

## App fails at startup with a Secrets Manager error

1. Instance has the IAM role attached (EC2 console > instance > IAM role).
2. Role policy allows `secretsmanager:GetSecretValue` on this stack's secret
   ARN — a renamed/recreated secret changes the ARN suffix.
3. `DB_SECRET_ID` and `AWS_REGION` in the systemd unit match the deployed
   secret; check with `systemctl cat notes-app`.

## Notes disappear after instance restart

They should not — notes live in RDS. If they do, the app is probably pointed
at the wrong database (check the secret's `host`/`dbname`), which is exactly
why the restart check is in the verification list.

## Proving the database is private

- RDS console: "Publicly accessible: No."
- From a laptop: `nc -vz <rds-endpoint> 5432` must time out/fail.
- Route tables: private subnets have no route to the internet gateway.
