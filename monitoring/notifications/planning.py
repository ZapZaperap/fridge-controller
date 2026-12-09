"""Plan bounded delivery attempts without making network requests."""

from evaluator import Evaluator


class Planner:
    MAX_ATTEMPTS = 5
    BACKOFF = (5, 15, 60, 300, 300)

    def __init__(self, ledger, now: float):
        self.ledger = ledger
        self.evaluator = Evaluator(now)
        for name in ledger.delivered:
            self.evaluator.rules[name].qualified = True
        self.candidates = []
        self.attempts = {}
        self.next_send_at = now

    def update(self, now: float):
        self.evaluator.tick(now)
        qualified = {}
        for name, rule in self.evaluator.rules.items():
            observed = self.evaluator.inputs[name]
            # A qualified but no-longer-observed failure must not be sent.
            # Recovery still requires its complete healthy qualification.
            qualified[name] = (
                rule.qualified if observed is rule.qualified else None
            )
        self.candidates = self.ledger.pending(qualified)
        self.attempts = {
            event: value for event, value in self.attempts.items()
            if event in self.candidates
        }

    def next_attempt(self, now: float) -> tuple[str, str] | None:
        """Reserve one attempt. The caller must report its outcome."""
        self.update(now)
        if now < self.next_send_at:
            return None
        for event in self.candidates:
            count, retry_at = self.attempts.get(event, (0, now))
            if count >= self.MAX_ATTEMPTS or now < retry_at:
                continue
            self.attempts[event] = (
                count + 1, now + self.BACKOFF[count],
            )
            self.next_send_at = now + 5
            return event
        return None

    def report(self, event: tuple[str, str], outcome: str,
               *, now: float | None = None, retry_after: float | None = None):
        """Outcome is success, retry, or permanent.

        The eventual delivery worker must serialize attempts and reports.
        A successful in-flight alert is acknowledged even if evidence changed;
        a later qualified recovery can then describe its resolution.
        """
        if outcome not in {"success", "retry", "permanent"}:
            raise ValueError("Invalid delivery outcome")
        if outcome == "retry" and retry_after is not None:
            if now is None:
                raise ValueError("Retry cooldown requires current time")
            self.next_send_at = max(
                self.next_send_at, now + max(0, min(86400, retry_after)),
            )
        if outcome == "success":
            self.ledger.acknowledge(*event)
        elif outcome == "permanent" and event in self.attempts:
            self.attempts[event] = (self.MAX_ATTEMPTS, 0)
