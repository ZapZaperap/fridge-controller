# Ansible deployment

The controller role installs Python dependencies, application files,
configuration, and a templated systemd unit. It preserves password contents.

Systemd reloads when the controller unit changes.
The role records whether the controller is running before deployment changes.
Changed dependencies, application files, configuration, or unit notify a restart,
which runs only if the controller was running initially.
Stopped or absent services are not started. Boot enablement is left unchanged.
A changed config.yaml can still be picked up by the controller's live reload.
Restart runs the existing controller shutdown/startup logic, including OFF requests.
Production execution requires separate authorization.

## Scope

Manage the controller installation while preserving application behavior and
the existing production settings. The account, installation path, and nested
configuration overrides are configurable. Installation-specific settings belong
in the ignored inventory/hosts.local.yml file.

This controller playbook does not manage the shared Mosquitto configuration
or password file. ACL authorization uses the separate broker playbook; see
the [broker runbook](broker-runbook.md). An include_dir remains deferred.
ESPHome compilation and flashing are outside this deployment.

## Production baseline

- Platform: Debian 13 (trixie), ARM64.
- Controller virtual environment: Python 3.13.5.
- Python dependencies: paho-mqtt 2.1.0 and PyYAML 6.0.3.
- Installation account and paths: recorded in the ignored local inventory.

## Validation and prerequisites

Run Ansible commands from this directory so ansible.cfg is loaded.
Local syntax validation: ansible-playbook --syntax-check playbooks/controller.yml.

Set the SSH hostname and login account in the local inventory. An SSH alias
can use the workstation's existing SSH configuration to select the login key.
Verify SSH and sudo access before deployment. The role preserves the existing
controller password file at the selected installation path and fails clearly
if it is missing. Its contents will not be read or copied into the repository.

See the [production deployment runbook](../docs/production-deployment.md) for
preflight, backup, change review, deployment, verification, and rollback.
Each production stage requires separate authorization before execution.

## New controller installations

The supported target remains Debian 13 ARM64. Native AMD64 containers are
used for isolated deployment testing; they do not verify Raspberry Pi binaries
or physical control behavior.

Generic role defaults use the fridge-controller user and group, install under
/opt/fridge-controller, and expect mqtt-password in that directory. The
service name remains fridge-controller. MQTT and control settings start from
controller/config.yaml; fridge_controller_config_overrides recursively
overrides those settings. The role enforces the password-file path separately.

Account management is opt-in. With fridge_controller_manage_account: false
(the default), the selected account and group must exist and are not modified.
With true, Ansible manages a dedicated system user/group, sets the account
home to /nonexistent and shell to /usr/sbin/nologin, and creates no home
directory. Enabling this for an existing account can change its settings;
leave it disabled for personal login accounts.

Before deployment, provide SSH/sudo access, a configured local mosquitto.service,
and the controller MQTT identity with appropriate topic permissions. The
current service unit requires the local broker service. Linux account
provisioning does not create MQTT accounts or credentials.

Provision a nonempty regular password file outside Git at the selected
installation directory's mqtt-password path. Create its parent directory
first and keep the file private, for example root-owned mode 0600. The role
checks metadata before making installation changes, preserves the contents,
and sets the final owner/group and mode 0600. Do not put credentials in inventory.

From the ansible directory, copy and edit the example inventory:

```bash
cp inventory/hosts.example.yml inventory/hosts.local.yml
```

Replace the placeholder hostname and SSH user and review MQTT topics and
control settings. hosts.local.yml is ignored by Git and is the default inventory.
Create it only for a new installation; preserve an existing local inventory.
The intended inventory can also be supplied explicitly:

```bash
ansible-playbook -i inventory/hosts.local.yml playbooks/controller.yml --check --diff --ask-become-pass
```

APT check mode requires python3-apt to be installed already. Check mode cannot
bootstrap prerequisites for later tasks; a full installed-state check also
needs the Python deployment dependencies available. If the account/group is
absent, the first dry-run explicitly reports a partial preview: it predicts
account creation and skips dependent installation tasks without creating
accounts or files. Repeat check mode after installation for the complete view.

After reviewing the preview and authorizing installation:

```bash
ansible-playbook -i inventory/hosts.local.yml playbooks/controller.yml --diff --ask-become-pass
```

Verify ownership and permissions and repeat deployment to confirm changed=0.
A fresh controller service remains stopped and disabled; installation is not
authorization to activate the fridge. Existing runtime state and boot
enablement remain preserved. Back up existing installations and follow the
production runbook before applying changes to a running system.

## Shared Shelly MQTT prefix

Set fridge_shelly_mqtt_prefix once in the inventory used for the controller,
broker, and telemetry playbooks. Its shared default is splug1. For example:

```yaml
fridge_shelly_mqtt_prefix: fridge-plug
```

The three roles depend on the internal fridge_mqtt role, which supplies the
default and validates the prefix before their deployment tasks. Prefixes must
be nonempty and contain only letters, digits, underscores, and hyphens.
fridge-sensor and fridge-controller are reserved to prevent topic collisions.

The controller uses `<prefix>/rpc`. Broker permissions use the same prefix for
Shelly commands, availability, events, and component status. Telegraf consumes
`<prefix>/events/rpc` and sets its Shelly device tag to `<prefix>`; changing the
prefix therefore changes the device identity attached to new measurements.
The static ACL and Telegraf examples remain references for the splug1 default;
Ansible renders the selected prefix from those examples.

Use the same inventory and value for all three playbooks. A direct
fridge_controller_config_overrides.mqtt.shelly_rpc_topic value must match the
shared prefix followed by /rpc; conflicting values fail controller preflight.

This setting does not reconfigure the Shelly itself. Its configured MQTT prefix
must match, and any production prefix change needs a separately reviewed
rollout across the device and dependent services.

Sensor topics, the controller status namespace, and the fridge-controller/rpc
response route remain unchanged. Other controller topic overrides do not
automatically propagate to the remaining integrations.
See the [MQTT conventions](../docs/mqtt-contract.md) for supported names,
the distinction between Linux and MQTT identities, and shared-broker limits.

## Deployment verification

The initial production deployment succeeded. The controller remained inactive
and disabled; directory permissions were verified as 755 and controller.py,
config.yaml, and mqtt-password as owned by the configured service account with
mode 600. The subsequent deployment
reported changed=0 with no failures.

System prerequisites are python3, python3-venv, and python3-packaging.
The first check-mode run required separately bootstrapping python3-packaging:
check mode predicts prerequisite installation without making those packages
available to later tasks.

Production backup locations are recorded outside the tracked repository.

## Deferred credential management

- Choose encrypted credential storage in Git or a comparable system, including
  provisioning credentials on a replacement Pi.
- Keep plaintext credentials and decryption keys outside the repository.
