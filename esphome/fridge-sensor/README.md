# Fridge sensor configuration

The configuration uses an esp32dev board with a keg-wall sensor on GPIO18
and a fridge-air sensor on GPIO16. Physical hardware validation remains deferred.

The mqtt_broker substitution defaults to mqtt.example.invalid, a placeholder.
Override it with your broker address before validation or building firmware.
From the repository root:

    esphome -s mqtt_broker mqtt.example.lan config esphome/fridge-sensor/fridge-sensor.yaml

This validates configuration only; it does not compile or upload firmware.

Provide these existing secret references through an ignored secrets.yaml
beside the configuration: wifi_ssid, wifi_password, fallback_password,
ota_password, mqtt_username, mqtt_password, and api_encryption_key.
Keep actual values outside Git.

Keep the fridge-sensor node name and existing sensor names when using the
current controller, ACL, and telemetry configuration. Changing MQTT names
requires coordinated updates to those consumers.

The ESPHome version used for the production firmware build is not recorded.
Local configuration validation does not establish hardware compatibility.
