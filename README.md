# Fridge Controller

A temperature monitoring and control system based on an ESP32, DS18B20 temperature sensors, MQTT, and a Raspberry Pi.

## Components

- **ESP32:** Runs ESPHome firmware and publishes temperature measurements through MQTT.
- **Raspberry Pi:** Runs a Python application that processes sensor measurements and implements the controller.
- **Mosquitto:** MQTT broker connecting the components.
- **Shelly:** Switches the fridge through MQTT RPC, with a controller-requested automatic OFF timer.
- **systemd:** Manages the Python application as a background service.
- **Diagnostic watcher:** An optional script reports sensor update outages without controlling the fridge.

## Repository structure

- `controller/` — Python controller application
- `esphome/` — ESP32 firmware configuration
- `systemd/` — Service definitions
- `ansible/` — Controller and optional integration deployment automation
- `ansible/tests/` — Disposable-container deployment tests
- `mosquitto/` — Reference ACL and authorization tests
- `monitoring/telegraf/` — MQTT ingestion configuration and parser tests
- `monitoring/notifications/` — Independent ntfy monitor and unit tests
- `docs/` — Architecture and operational documentation

## Existing behavior

ESPHome samples keg-wall and fridge-air temperatures every 10 seconds. The controller normally regulates keg-wall temperature around 11°C: cooling turns ON above 11.3°C and OFF below 10.7°C, retaining the current relay state between those thresholds.

If only the air sensor is fresh, the controller uses air temperature with the same configured thresholds. If only the keg sensor is fresh, keg regulation continues without the air safety cutoff. If neither sensor is fresh, it requests OFF. Fresh air readings at or below 4°C also request OFF.

Normal cycling uses a 300-second minimum OFF time and a 120-second minimum ON time. Safety OFF decisions override the minimum ON time. The current startup setting permits the first ON to bypass the OFF wait after OFF confirmation.

Every ON command requests a 60-second Shelly automatic OFF timer; the controller attempts to refresh it every 20 seconds while cooling is requested. Actual Shelly timer behavior still requires verification.

See [docs/architecture.md](docs/architecture.md) for exact boundaries, MQTT topics, and failure-handling limits.

See [MQTT conventions](docs/mqtt-contract.md) for supported names,
configurable settings, and integration limits.

See the [TODO roadmap](docs/todo.md) for telemetry, MQTT write restrictions,
and failure notifications, including discovery work and acceptance criteria.

## Runtime requirements and installation layout

The controller requires Python with `paho-mqtt>=2.1,<3` and `PyYAML>=6,<7`, as specified in `controller/requirements.txt`. The optional `controller/watch-fridge-sensors.py` also requires the external `mosquitto_sub` command.

The controller accepts a configuration path as its first argument, defaulting to `config.yaml` in the working directory. The example service explicitly supplies `/opt/fridge-controller/config.yaml`; the example configuration uses `/opt/fridge-controller/mqtt-password`. Keep actual secrets outside the repository.

The supplied service expects `controller.py`, `config.yaml`, `mqtt-password`, and `.venv/bin/python` under `/opt/fridge-controller`. Ansible supports account and path overrides through an ignored local inventory and preserves the existing password file. See [ansible/README.md](ansible/README.md) and the [production runbook](docs/production-deployment.md).

## Setup sequence

The supported deployment target is Debian 13 ARM64. The hardware configuration
uses an ESP32 esp32dev board, two DS18B20 sensors, and a Shelly Plug M Gen3.
See [the architecture](docs/architecture.md) for wiring and validation limits.
The supported MQTT layout is one fridge per broker.

1. Prepare the Pi with SSH/sudo access and an existing local Mosquitto service.
   Ansible installs controller prerequisites but does not install or bootstrap
   the broker. Check-mode prerequisites are described in the
   [Ansible guide](ansible/README.md).
2. Provision MQTT accounts and credentials outside Git. Review the
   [MQTT conventions](docs/mqtt-contract.md) and
   [broker runbook](ansible/broker-runbook.md) before applying ACLs, especially
   on a shared broker. The broker role requires Mosquitto 2.0.21 and the
   reviewed configuration layout; it is not a general broker installer.
   The reference ACL includes an unrelated hydrom/iSpindel rule that must be
   reviewed for your installation. Configure the Shelly's broker credentials
   and MQTT prefix to match the inventory; preserve the documented RPC routes.
3. Configure the ESPHome secret references and override the placeholder broker
   address, following the [sensor guide](esphome/fridge-sensor/README.md).
   Validate configuration before separately compiling or flashing firmware.
   Keep the documented node and sensor names for topic compatibility.
4. Create an ignored local inventory from
   [hosts.example.yml](ansible/inventory/hosts.example.yml), replacing the
   hostname and SSH-user placeholders. Review account, path, setpoint, and
   shared Shelly-prefix settings. Provision the controller's password file
   at the selected installation path before deployment; Ansible preserves
   its contents rather than creating credentials.
5. Follow the [Ansible guide](ansible/README.md) and
   [deployment runbook](docs/production-deployment.md) to review check mode,
   back up existing installations, deploy, and verify an unchanged repeat run.
   A fresh installation remains stopped and disabled. Deployment preserves
   an existing service's runtime state and boot enablement; starting the
   controller is a separate action that can operate the fridge.
6. Optionally add [telemetry](monitoring/telegraf/README.md) and
   [notifications](monitoring/notifications/README.md) using their linked
   runbooks. Neither is required for temperature control. These integrations
   have their own external credentials and prerequisites; controller
   installation alone does not provision them.

## Project status

The system was originally configured and developed directly on the devices.

The initial Ansible migration is complete. Deployment was verified on the production Pi, and an unchanged second run reported `changed=0`.

MQTT write restrictions and fridge temperature ingestion are deployed.
Telegraf writes fridge measurements to the `fridge` database with 30-day
retention; fermentation remains in `telegraf` with infinite retention.
Both temperatures were verified in Grafana Explore, fermentation ingestion
continued, and a repeat telemetry deployment reported `changed=0`.
Controller-status ingestion remains unverified in production while the
controller is intentionally inactive. Shelly power, current, voltage, and
cumulative energy ingestion are deployed and verified. Grafana panels are
deferred to the backlog.
See the [telemetry runbook](ansible/telemetry-runbook.md).

The independent ntfy.sh monitor is installed. Configuration validation and
repeat installation passed, and a separate direct test notification reached
Android. Monitor startup under production systemd restrictions and live
controller integration are deferred until the fridge's next normal use.
Screen-off and outside-LAN receipt remain unverified. See the
[notification runbook](ansible/notifications-runbook.md).

The files collected from the running system are the starting point for this migration.

Deployment is performed by explicitly running Ansible. Repository edits alone do not affect production. Deployment preserves the service's running/stopped and enabled/disabled states.

The configuration and unit were reconciled with production during deployment review. The production controller remains inactive and disabled. Firmware flashing, controller runtime verification, and physical actuator testing remain outside this migration.

## Development

Development takes place on Arch Linux. The production Pi runs Debian 13 (trixie), ARM64.

See [docs/architecture.md](docs/architecture.md) for technical details.

## License

This project is licensed under the [MIT License](LICENSE).
Third-party dependencies retain their own licenses.
