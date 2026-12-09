# Fridge notification installation runbook

Status: isolated deployment, idempotence, prerequisite, and rollback checks passed.
Production installation, configuration validation, and repeat installation
passed on 2026-12-07. A separate test publication reached Android.
Production monitor startup under systemd restrictions and live controller
integration are deferred until the fridge's next normal use. Every remaining
production stage requires separate approval.

## Production verification — 2026-12-07

- Preflight confirmed the controller inactive/disabled, the monitor absent,
  and the required Python packages installed.
- The broker configuration, ACL, and service-state records were backed up in
  a root-only directory. The backup location is recorded outside Git;
  password contents were excluded.
- The dedicated fridge-monitor MQTT account and protected password/topic
  files were provisioned outside Git. Existing broker accounts were retained.
- The reviewed read-only ACL entry was deployed and Mosquitto reloaded.
  The broker remained active/enabled and the controller inactive/disabled.
- Authentication and subscription acceptance for fridge-controller/status
  and fridge-controller/online passed with the stored monitor credential.
  This check published nothing and did not verify message delivery or denied
  writes on production; write restrictions were tested in isolation.
- Initial installation stopped at Ansible's unprivileged-user temporary-file
  permissions step. Configuration validation now invokes runuser from the
  privileged task and still executes as fridge-notifications. No temporary-file
  permission relaxation or additional package was needed.
- Installation then passed (ok=23, changed=3, failed=0). Repeat installation
  passed (ok=22, changed=0, failed=0), including configuration validation as
  the notification account.
- Final service-state verification showed the controller inactive/disabled
  and the monitor inactive/static, both with MainPID=0. The controller's
  notification dependency drop-in was loaded.
- A separately approved HTTPS test publication ran as the notification
  account. ntfy.sh accepted it and the owner confirmed Android receipt.
  Neither service was started. This direct publication did not exercise the
  monitor runtime or its systemd restrictions.

On 2026-12-09 the owner deferred production monitor startup and live controller
integration until the fridge's next normal use. Screen-off delivery and
receipt outside the LAN remain unverified. Starting the real controller can
operate the fridge and requires separate approval; no physical fault simulation
is required to check normal startup and status consumption.

## Scope and prerequisites

The separate playbooks/notifications.yml playbook installs the monitor without
starting, restarting, or enabling either service. It requires an existing
inactive fridge-controller.service and an inactive or absent notification
service. Updating a running installation requires a separately reviewed
procedure; this role does not stop services to make its prerequisites pass.

The monitor runs as fridge-notifications from /opt/fridge-notifications with
its own virtual environment. Its state directory is
/var/lib/fridge-notifications, owned by that account with mode 0700.
Configuration is /etc/fridge-notifications/config.toml.

Before installation, provision the dedicated fridge-monitor MQTT account
outside Git through a separately approved procedure. Preserve all existing
broker accounts and password-file contents. Apply the reviewed ACL through
the separate broker playbook only after authorization, with a backup and
rollback plan. The new identity has broad authenticated reads and no writes.
Verify allowed subscriptions and denied publications, especially splug1/rpc,
using the isolated ACL matrix before production enforcement.

Externally provision these nonempty regular root-owned files with mode 0600
or 0640; do not display their contents or copy them into repository backups:

- /etc/fridge-notifications/mqtt-password: the dedicated MQTT account password.
- /etc/fridge-notifications/ntfy-topic: a randomly generated topic of 32–128
  letters, digits, underscores, or hyphens.

The role inspects metadata only, then sets root:fridge-notifications mode 0640
and directory mode 0750 so the service can read the files. Contents are never
managed by Ansible. The installed --check-config command reads and validates
them as the service account without connecting to MQTT or ntfy.

The topic uses hosted ntfy.sh; no local ntfy server, VPN, or inbound port is
needed. Free unreserved topics are not authenticated private channels. Keep
the topic outside Git and send minimal operational content.

## Local validation and known limits

The 77 notification tests passed using synthetic data, mocked systemd/MQTT,
and a loopback-only fake HTTP endpoint. No live ntfy publication was performed.
Run from the repository root after installing the pinned test dependency:

```bash
python3 -m unittest discover -s monitoring/notifications/tests
```

Isolated systemd lifecycle checks used harmless controller and monitor stub
processes in fridge-notification-lifecycle-test with networking disabled.
They verified direct monitor-start rejection, controller-triggered startup,
explicit restart propagation, monitor-first shutdown, controller crash and
automatic recovery, monitor crash isolation, and no independent boot enablement.
PID and controller InvocationID checks distinguished a monitor restart from
a new controller session.

Rootless systemd could not retain CAP_SYS_ADMIN for the reviewed hardening.
The fixture therefore overrode PrivateTmp, ProtectHome, ProtectSystem, and
RestrictAddressFamilies. These overrides exist only inside that test container;
the repository service retains its hardening. Production hardening and actual
monitor startup under that unit remain unverified. Initial fixture failures
and transient systemd active states were not counted as successful startups;
the final checks required recorded startup of the actual stub process.

### Deployment verification — 2026-10-30

Tests ran in network-isolated Debian containers with dummy secrets and a
harmless controller stub. Python prerequisites and the pinned MQTT wheel
were cached in the test image before offline execution.

- Missing ACL verification, insecure secret permissions, and an active
  controller stub were rejected before installation changes.
- Fresh check mode reported its partial scope (ok=11, changed=2, failed=0),
  creating no service account or application files.
- Installation passed after adding the initially omitted status.py.
- Rollback restored the baseline service configuration while preserving
  the service account, secret contents, and notification history.
- Reinstallation after rollback passed (ok=23, changed=6, failed=0).
- Normal repeat passed (ok=22, changed=0, failed=0).
- Installed-state check mode passed (ok=21, changed=0, failed=0).
- The controller remained inactive/disabled and the monitor inactive/static,
  both with MainPID=0. Secret contents and retained history were unchanged.

The dependency task reads pins from requirements.txt and passes package names
to Ansible so installed-state check mode can compare versions accurately.
Earlier requirements-file-based check mode predicted a change despite normal
idempotence; that prediction was not counted as a passing check.

### End-to-end verification — 2026-10-30

The installed monitor runtime passed an isolated test using authenticated
Mosquitto and a loopback-only fake HTTP endpoint:

- Retained startup messages did not trigger alerts.
- A sustained FAULT triggered an alert after the configured delay.
- A simulated HTTP failure caused a delayed retry and successful delivery.
- Delivered-alert history survived a monitor restart without duplication.
- Sustained recovery produced one recovery notification.

The test ran directly in the container, outside the systemd service.
Production hardening, startup as the service account, and live ntfy.sh/Android
delivery were unverified at that stage. No production services were contacted
by that isolated test. Later direct Android delivery is recorded above;
production startup under the systemd unit remains deferred.

## Production review and installation

Record runtime states, boot enablement, existing drop-ins, and whether managed
paths exist. Back up existing units, configuration, and source files outside
loaded configuration paths; keep secret contents out of review output.
The role also backs up overwritten application/configuration/unit files.
Review the installed configuration and confirm its state path and MQTT identity.

After account/ACL verification, secret provisioning, local deployment tests,
and separate approval, run from the ansible directory:

```bash
ansible-playbook playbooks/notifications.yml --check --diff --ask-become-pass -e fridge_notifications_mqtt_acl_verified=true
```

APT check mode requires python3-apt to be present already; it cannot bootstrap
that dependency during a dry-run. Verify this prerequisite before check mode.
When the notification account or group is absent, the first-install dry-run
explicitly reports a partial preview: it checks prerequisites and predicts
account creation, but skips dependent application, permission, and service
installation tasks. It creates no accounts or files. Review the repository
sources and units before installation, then repeat check mode afterward for
the complete installed-state comparison.
Check mode never executes configuration validation against files and users
that it has only predicted creating. It is not an ingestion or health test.
After reviewing the result and receiving explicit installation approval:

```bash
ansible-playbook playbooks/notifications.yml --diff --ask-become-pass -e fridge_notifications_mqtt_acl_verified=true
```

Verify controller and monitor remain inactive, controller boot enablement is
unchanged, the monitor is static, secrets/configuration have the intended
metadata, and the service account passes --check-config. Repeat installation
to verify changed=0. Do not start the controller to validate installation.

Controller startup operates the fridge and requires separate approval.
Any live ntfy/Android receipt test also requires separate approval, including
screen-off delivery and receipt outside the LAN. Installation is not proof
of live notification delivery or production controller-status compatibility.

## Rollback

With explicit approval, while the controller remains inactive, restore prior
application/configuration/unit files and the controller drop-in from backups.
Remove only newly introduced files that were previously absent. Reload systemd
metadata and verify both services remain inactive and controller boot
enablement is unchanged. Do not delete credentials, the service account,
notification history, or shared broker data as part of configuration rollback.
Any broker ACL/account rollback is separate and must preserve unrelated clients.
