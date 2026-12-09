"""Track live MQTT evidence without networking or wall-clock timestamps."""

from status import parse_status


class Evidence:
    def __init__(self, now: float):
        self.connected = False
        self.online = None
        self.status = None
        self.last_status_at = None
        self.health_deadline = now + 60

    def connection(self, connected: bool, now: float):
        self.connected = connected
        if not connected:
            self.status = None
            self.last_status_at = None
            self.online = None
            self.health_deadline = min(self.health_deadline, now + 60)

    def online_message(self, payload: str, *, retained: bool, now: float):
        if retained or not self.connected:
            return
        if payload not in ("true", "false"):
            raise ValueError("Invalid controller online payload")
        if payload == "true" and self.online is False:
            self.status = None
            self.last_status_at = None
        self.online = payload == "true"
        if not self.online:
            self.status = None
            self.last_status_at = None
            self.health_deadline = min(self.health_deadline, now + 60)

    def status_message(self, payload: str, *, retained: bool, now: float):
        if retained or not self.connected:
            return
        status = parse_status(payload)
        if not status["mqtt_connected"]:
            self.status = None
            self.last_status_at = None
            self.health_deadline = min(self.health_deadline, now + 60)
            return
        self.status = status
        self.last_status_at = now
        if self.online is not False:
            self.health_deadline = now + 60

    def current(self, now: float) -> dict | None:
        if (
            not self.connected
            or self.online is False
            or self.last_status_at is None
            or now - self.last_status_at >= 30
        ):
            return None
        return self.status

    def health_overdue(self, now: float) -> bool:
        return self.current(now) is None and now >= self.health_deadline
