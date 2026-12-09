# Fridge notifications

The monitor is installed. Configuration validation, repeat installation,
and a separate direct Android delivery test passed. Production startup under
systemd restrictions and live controller integration remain deferred.
See the [installation runbook](../../ansible/notifications-runbook.md) for
verification details.

## Architecture

A separate Python MQTT consumer sends alerts through outbound HTTPS to
https://ntfy.sh. Android subscribes through the ntfy app. No inbound ports,
VPN, local ntfy server, InfluxDB queries, or controller-code changes are needed.

The monitor subscribes to fridge-controller/status and
fridge-controller/online using a dedicated read-only MQTT account.
Adding that account and its ACL requires separate review and approval.
The monitor must never publish MQTT commands.

## Lifecycle

The monitor runs only while fridge-controller.service is active.
The controller requests monitor startup through a weak Wants dependency;
monitor failure must not prevent controller startup or stop the controller.

The monitor follows controller stop/restart operations and is ordered after
the controller, so it stops first during shutdown. It has no independent
boot enablement. Starting the monitor directly must not start the controller.
The exact systemd configuration must pass isolated lifecycle tests before use.

No manual armed/disarmed setting is required. Installing or updating the
monitor must not start an inactive controller.

## Alert rules

| Condition | Qualification |
|---|---|
| FAULT / both sensors stale | Continuous for 30 seconds |
| Either degraded mode | Continuous degraded operation for 5 minutes |
| Shelly command-failure count >= 3 | Continuous for 30 seconds |
| Requested/actual disagreement | Continuous confirmed disagreement for 3 minutes |
| MQTT disconnected, controller offline, or no fresh status | 60 seconds |
| Recovery from a notified condition | Healthy for 30 seconds |

Send one alert per qualified condition and one useful recovery.
Changing reason text or switching between degraded modes must not create spam.
Do not send recovery messages for conditions that never produced an alert.
Unknown output is not a confirmed mismatch. Document that actual output
may be remembered rather than freshly verified.

Only fresh, valid, non-retained status establishes current controller health.
Retained messages must not trigger fault/recovery transitions on their own.
At startup allow 60 seconds to establish health before reporting its absence.
While status is unavailable, suspend status-derived timers and recovery;
report the health problem instead of inferring current sensor/relay state.

Persist notification/deduplication state atomically across monitor restarts.
Do not persist monotonic timer values across processes or replay obsolete
alerts after intentional controller downtime. Test controller-session handling.

## Delivery and secrets

Use a long randomly generated ntfy topic stored outside Git. Free unreserved
ntfy.sh topics have no authenticated read/write isolation; anyone knowing
the topic can read messages or publish to it. Send minimal operational
information and never credentials, private URLs, or raw configuration.

The topic must not appear in logs, exception messages, or command arguments.
MQTT credentials and notification settings remain outside Git.
No live ntfy publication occurs during automated tests.

Perform delivery separately from MQTT observation and condition evaluation.
Use bounded queues, request timeouts, retry backoff, and rate limits.
Discard obsolete pending messages rather than sending stale failures after
recovery. Do not retry permanent HTTP failures indefinitely.
ntfy failures must have no effect on temperature control.

## Validation and limitations

Test thresholds, flapping, partial/invalid status, retained startup messages,
reconnects, monitor restarts, counter resets, and bounded delivery failures
with synthetic messages and a local HTTP endpoint.

Use disposable systemd fixtures to verify controller start, stop, restart,
automatic crash recovery, direct monitor-start rejection, and monitor failure
isolation. Do not operate the real fridge during these tests.

Android receipt requires a separately approved live notification test.
Verify delivery with the screen off and outside the LAN.

This design cannot report complete Pi/internet failure during the outage.
Because monitoring stops with the controller, it also cannot reliably notify
when the controller service itself becomes inactive or fails permanently.
Controller health alerts apply while its systemd service remains active.
ntfy.sh availability and free-service limits remain external dependencies.
Grafana panels remain deferred and do not block this work.
