"""Pure timing rules; no networking or notification delivery."""

from dataclasses import dataclass


@dataclass
class Rule:
    alert_after: float
    recovery_after: float = 30.0
    qualified: bool = False
    pending_since: float | None = None

    def __post_init__(self):
        if self.alert_after < 0 or self.recovery_after < 0:
            raise ValueError("Durations must be non-negative")

    def observe(self, failing: bool | None, now: float) -> str | None:
        """Return 'alert', 'recovery', or None using monotonic time.

        None means current evidence is unavailable. Call regularly while
        evidence remains fresh; callers must invalidate stale evidence.
        """
        if failing is None:
            self.pending_since = None
            return None

        if failing == self.qualified:
            self.pending_since = None
            return None

        if self.pending_since is None:
            self.pending_since = now

        delay = self.alert_after if failing else self.recovery_after
        if now - self.pending_since < delay:
            return None

        self.qualified = failing
        self.pending_since = None
        return "alert" if failing else "recovery"
