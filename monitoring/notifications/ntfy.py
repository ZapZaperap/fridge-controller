"""Minimal ntfy transport. Constructing a client sends nothing."""

from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import http.client
import re
import ssl
import time

MESSAGES = {
    "controller_health": (
        "Controller MQTT health unavailable.",
        "Controller MQTT health restored.",
    ),
    "fault": (
        "Controller FAULT: both temperature sensors unavailable.",
        "Controller returned to NORMAL after FAULT.",
    ),
    "degraded": (
        "Controller has remained in degraded operation.",
        "Controller returned to NORMAL after degraded operation.",
    ),
    "command_failures": (
        "Repeated Shelly command failures.",
        "Shelly command-failure condition cleared.",
    ),
    "output_mismatch": (
        "Requested and reported Shelly output disagree.",
        "Requested and reported Shelly output agree again.",
    ),
}


@dataclass(frozen=True)
class Result:
    outcome: str
    retry_after: float | None = None


def retry_delay(value, now):
    if not value:
        return None
    try:
        if value.strip().isdigit():
            delay = int(value.strip())
        else:
            delay = parsedate_to_datetime(value).timestamp() - now
        return max(0, min(86400, delay))
    except (ValueError, TypeError, OverflowError):
        return None


class NtfyClient:
    def __init__(self, topic: str, *, connection_factory=None):
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", topic):
            raise ValueError("Invalid notification topic")
        self._topic = topic
        # Tests inject a loopback connection; production uses verified HTTPS.
        self._connection_factory = connection_factory or (
            lambda: http.client.HTTPSConnection("ntfy.sh", timeout=5)
        )

    def send(self, event: tuple[str, str]) -> Result:
        name, transition = event
        if name not in MESSAGES or transition not in {"alert", "recovery"}:
            raise ValueError("Invalid notification event")
        body = MESSAGES[name][transition == "recovery"].encode("utf-8")
        connection = None
        try:
            connection = self._connection_factory()
            connection.request(
                "POST", "/" + self._topic, body=body,
                headers={
                    "Content-Type": "text/plain; charset=utf-8",
                    "Title": "Fridge " + transition,
                },
            )
            response = connection.getresponse()
            code = response.status
            delay = retry_delay(response.getheader("Retry-After"), time.time())
            if 200 <= code < 300:
                return Result("success")
            if code in {408, 429} or 500 <= code < 600:
                if code == 429 and delay is None:
                    delay = 60
                return Result("retry", delay)
            return Result("permanent")
        except ssl.SSLCertVerificationError:
            return Result("permanent")
        except (OSError, http.client.HTTPException):
            # Never return exception text: it could contain the secret topic.
            return Result("retry")
        finally:
            if connection is not None:
                connection.close()
