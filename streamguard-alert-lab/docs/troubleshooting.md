# Troubleshooting StreamGuard alerts

How I would work the three classic monitoring tickets: it paged and
shouldn't have, it should have paged and didn't, and it won't clear.

## "We got paged, but nothing was wrong" (false positive)

1. Read the alert literally first: rule, observed value, threshold,
   first/last seen, repeat count. A CPU alert at 91% for 15 minutes is
   the rule working; the question is whether the threshold matches
   reality.
2. Check for a known cause in that window: patching, backup, month-end
   job, load test. If it is recurring and expected, that is a
   maintenance window or a schedule-aware threshold, not a higher
   threshold that also hides real incidents.
3. Check whether it was a spike the evaluation periods should have
   absorbed. If one 5-minute period breached, look at datapoints-to-alarm
   settings before touching the threshold.
4. Tune one variable, note it in the ticket, and watch the next cycle.
   Raising thresholds until pages stop is how monitoring quietly dies.

## "Something broke and nobody was paged" (false negative)

1. Was the signal even arriving? Check the log group / metric for
   datapoints during the incident. No data + `treat_missing_data =
   notBreaching` = silence by design; that is why CPU, status, and
   heartbeat alarms here treat missing data as breaching.
2. Was the metric filter pattern matching? `ERROR` will not match
   `error:` or a JSON field. Test the filter against real log lines in
   the CloudWatch console before assuming the alarm is broken.
3. Did the alarm fire but notification fail? SNS subscription still in
   "PendingConfirmation", email in spam, or the topic policy changed.
   Alarm history shows state changes separately from notifications.
4. Did deduplication hide it? In the Python engine, check the suppressed
   count and fingerprint: same rule + source + subject inside the
   cooldown is one alert by design. A *different* failure with the same
   fingerprint is a fingerprint-design bug — widen the fingerprint.
5. Close the loop: add the missed case as a synthetic event + unit test
   (or a new alarm) so the same silence cannot recur unnoticed.

## "The heartbeat alarm won't clear"

1. Confirm the app/agent is actually emitting `HEARTBEAT` lines again —
   search the log group, do not trust the process list alone. A running
   process with a wedged logging thread is still silent.
2. Check clock and timezone assumptions in whatever emits the heartbeat;
   a job that drifted an hour looks exactly like a missing job.
3. Check the agent's IAM permissions if logs stopped after a policy
   change (`logs:PutLogEvents` on the right log group), and disk space
   on the host — a full disk stops logging before it stops the app.
4. Remember evaluation periods: with 3 × 5-minute periods, recovery
   takes up to 15 minutes of good heartbeats to flip back to OK. That
   delay is deliberate hysteresis, not a stuck alarm.

## General habits

- Every alert should link a runbook; an alert with no next step is a
  dashboard widget, not a page.
- Review fired alerts weekly: pages that needed no action get tuned or
  demoted to warnings; warnings nobody reads get deleted. Fewer, better
  alerts beat comprehensive noise.
- Test the paging path on a schedule (synthetic alert to SNS). The worst
  time to learn notifications are broken is during a real outage.
