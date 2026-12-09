"""Read-only MQTT adapter; no notification delivery."""

import time
import paho.mqtt.client as mqtt

STATUS_TOPIC = "fridge-controller/status"
ONLINE_TOPIC = "fridge-controller/online"


class MQTTAdapter:
    def __init__(self, planner, lock, *, clock=time.monotonic, client=None):
        self.planner = planner
        self.lock = lock
        self.clock = clock
        self.invalid_messages = 0
        self.client = client if client is not None else mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id="", clean_session=True, protocol=mqtt.MQTTv311,
        )
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = self.on_disconnect
        self.client.on_subscribe = self.on_subscribe
        self.client.on_message = self.on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

    def connection(self, connected):
        with self.lock:
            now = self.clock()
            self.planner.evaluator.evidence.connection(connected, now)
            self.planner.update(now)

    def start(self, host, port, username, password):
        self.client.username_pw_set(username, password)
        self.client.connect_async(host, port, keepalive=30)
        self.client.loop_start()

    def stop(self):
        self.connection(False)
        self.client.disconnect()
        self.client.loop_stop()

    def on_connect(self, client, userdata, flags, reason_code, properties):
        self.connection(False)
        if reason_code != 0:
            return
        result, _ = client.subscribe(
            [(STATUS_TOPIC, 1), (ONLINE_TOPIC, 1)])
        if result != mqtt.MQTT_ERR_SUCCESS:
            self.connection(False)

    def on_subscribe(self, client, userdata, mid, reason_codes, properties):
        accepted = len(reason_codes) == 2 and all(
            getattr(code, "value", code) < 128 for code in reason_codes)
        self.connection(accepted)

    def on_disconnect(self, client, userdata, flags, reason_code, properties):
        self.connection(False)

    def on_message(self, client, userdata, message):
        if message.retain or message.topic not in {STATUS_TOPIC, ONLINE_TOPIC}:
            return
        if len(message.payload) > 8192:
            self.invalid_messages += 1
            return
        try:
            payload = message.payload.decode("utf-8")
            with self.lock:
                now = self.clock()
                evidence = self.planner.evaluator.evidence
                if message.topic == STATUS_TOPIC:
                    evidence.status_message(payload, retained=False, now=now)
                else:
                    evidence.online_message(payload, retained=False, now=now)
                self.planner.update(now)
        except (UnicodeError, ValueError, OverflowError, RecursionError):
            # Count invalid input without logging payloads or credentials.
            self.invalid_messages += 1
