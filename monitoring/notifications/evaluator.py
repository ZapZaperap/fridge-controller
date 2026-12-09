"""Combine live evidence and timing rules; no delivery or persistence."""

from freshness import Evidence
from rules import Rule
from status import conditions


class Evaluator:
    def __init__(self, now: float):
        self.evidence = Evidence(now)
        self.inputs = {}
        self.rules = {
            "controller_health": Rule(alert_after=0),
            "fault": Rule(alert_after=30),
            "degraded": Rule(alert_after=300),
            "command_failures": Rule(alert_after=30),
            "output_mismatch": Rule(alert_after=180),
        }

    def tick(self, now: float) -> list[tuple[str, str]]:
        """Return qualified (condition, transition) pairs.

        Call regularly, using the same monotonic clock as evidence updates.
        Transitions do not imply successful notification delivery.
        """
        status = self.evidence.current(now)
        inputs = conditions(status, healthy=status is not None)
        if status is not None:
            inputs["controller_health"] = False
            if status["mode"] != "NORMAL":
                for name in ("fault", "degraded"):
                    if inputs[name] is False:
                        inputs[name] = None
        else:
            # Evidence already applies the 60-second health deadline.
            # Before that deadline, missing evidence cannot prove recovery.
            inputs["controller_health"] = (
                True if self.evidence.health_overdue(now) else None
            )

        self.inputs = inputs
        events = []
        for name, rule in self.rules.items():
            transition = rule.observe(inputs[name], now)
            if transition is not None:
                events.append((name, transition))
        return events
