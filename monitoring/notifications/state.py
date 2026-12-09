"""Durable delivery acknowledgements; no networking or persisted timers."""

import json
import os
from pathlib import Path
import tempfile

CONDITIONS = {
    "controller_health", "fault", "degraded",
    "command_failures", "output_mismatch",
}


class Ledger:
    def __init__(self, path: Path, session: str):
        if not isinstance(session, str) or not session:
            raise ValueError("Controller session is required")
        self.path = Path(path)
        self.session = session
        self.delivered = set()
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text())
                valid = (
                    isinstance(data, dict)
                    and set(data) == {"version", "session", "delivered"}
                    and type(data["version"]) is int
                    and data["version"] == 1
                    and isinstance(data["session"], str)
                    and isinstance(data["delivered"], list)
                    and all(isinstance(name, str) and name in CONDITIONS
                            for name in data["delivered"])
                    and len(set(data["delivered"])) == len(data["delivered"])
                )
                if not valid:
                    raise ValueError
            except (ValueError, TypeError):
                raise ValueError("Invalid notification state") from None
            if data["session"] == session:
                self.delivered = set(data["delivered"])

    def pending(self, qualified: dict) -> list[tuple[str, str]]:
        """Unknown evidence produces no delivery or recovery."""
        pending = []
        for name in sorted(CONDITIONS):
            value = qualified.get(name)
            if value is True and name not in self.delivered:
                pending.append((name, "alert"))
            elif value is False and name in self.delivered:
                pending.append((name, "recovery"))
        return pending

    def acknowledge(self, name: str, transition: str):
        """Call only after successful HTTP delivery."""
        if name not in CONDITIONS or transition not in {"alert", "recovery"}:
            raise ValueError("Invalid notification acknowledgement")
        delivered = self.delivered.copy()
        if transition == "alert":
            delivered.add(name)
        else:
            delivered.discard(name)
        data = {
            "version": 1, "session": self.session,
            "delivered": sorted(delivered),
        }
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", dir=self.path.parent,
                prefix=".notification-state-", delete=False,
            ) as stream:
                temporary = Path(stream.name)
                json.dump(data, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            self.delivered = delivered
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
