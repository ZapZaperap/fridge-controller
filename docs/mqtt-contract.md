# MQTT conventions

The initial supported layout is one fridge system per MQTT broker.
Multiple independent fridges require additional namespace and service work.

## Configurable settings

- Controller Linux user, group, and installation directory through Ansible.
- Broker address for ESPHome through the mqtt_broker substitution.
- Controller connection and control settings through its configuration.
- Shelly topic prefix through fridge_shelly_mqtt_prefix, shared by the
  controller, broker ACL, and Telegraf roles. The default is splug1.

The supplied controller service still requires a local mosquitto.service.
Changing a connection setting does not provision or reconfigure a broker.

## Supported names

| Component | MQTT account | Topic convention |
|---|---|---|
| ESPHome sensor | fridge-sensor | fridge-sensor/# |
| Controller | fridge-controller | Publishes fridge-controller/# and `<prefix>/rpc` |
| Shelly | splug | Publishes its permitted `<prefix>` topics and fridge-controller/rpc |
| Optional Telegraf ingestion | telegraf | Read-only |
| Optional notification monitor | fridge-monitor | Read-only |

MQTT accounts, MQTT client IDs, and Linux accounts are separate identities.
Changing the Linux service account does not rename MQTT accounts or topics.
The ACL authorizes MQTT usernames, not client IDs.

The sensor temperature topics remain:

- fridge-sensor/sensor/keg_wall_temperature/state
- fridge-sensor/sensor/fridge_air_temperature/state

Controller status and availability remain fridge-controller/status and
fridge-controller/online. Telegraf consumes status; notifications consume
status and availability.

RPC requests use `<prefix>/rpc`. The controller sends src=fridge-controller
and consumes replies on fridge-controller/rpc. Keep that response route.
Only the authenticated fridge-controller account may publish command RPCs.

Named authenticated clients have broad read access in the bundled ACL.
Write access is restricted by account and topic.

## Limits

These are supported conventions, not complete input validation. The controller
accepts additional MQTT configuration overrides, but arbitrary sensor,
controller, response-topic, or account renaming is not propagated through
the bundled integrations and requires coordinated changes.

The reference ACL also contains the owner's hydrom/iSpindel rule. That is
site-specific, not a required fridge component. Review all unrelated clients
before applying the broker role to another shared broker.

See [the architecture document](architecture.md) for payloads and
failure-handling details.
