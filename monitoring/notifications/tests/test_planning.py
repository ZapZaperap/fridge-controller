import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from planning import Planner
from state import Ledger

NORMAL = json.loads((
    Path(__file__).resolve().parents[2] / "telegraf/tests/fixtures/normal.json"
).read_text())


class PlannerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Ledger(Path(folder.name) / "state.json", "session-a")
        self.planner = Planner(self.ledger, 0)
        self.planner.evaluator.evidence.connection(True, 0)

    def sample(self, now, **changes):
        self.planner.evaluator.evidence.status_message(
            json.dumps({**NORMAL, **changes}), retained=False, now=now)

    def fault(self):
        for now in range(31):
            self.sample(now, mode="FAULT")
            self.planner.update(now)

    def test_retry_waits_without_acknowledging(self):
        self.fault()
        event = self.planner.next_attempt(30)
        self.assertEqual(event, ("fault", "alert"))
        self.planner.report(event, "retry")
        self.assertEqual(self.ledger.delivered, set())
        self.assertIsNone(self.planner.next_attempt(34))
        self.assertEqual(self.planner.next_attempt(35), event)

    def test_obsolete_alert_is_discarded_without_recovery(self):
        self.fault()
        event = self.planner.next_attempt(30)
        self.planner.report(event, "retry")
        self.sample(31)
        self.assertIsNone(self.planner.next_attempt(31))
        self.assertIsNone(self.planner.next_attempt(35))
        self.assertEqual(self.ledger.delivered, set())

    def test_success_prevents_repeated_alert(self):
        self.fault()
        event = self.planner.next_attempt(30)
        self.planner.report(event, "success")
        self.sample(40, mode="FAULT")
        self.assertIsNone(self.planner.next_attempt(40))

    def test_retry_count_is_bounded(self):
        self.fault()
        attempts = []
        for now in range(30, 1001):
            self.sample(now, mode="FAULT")
            event = self.planner.next_attempt(now)
            if event:
                attempts.append(now)
                self.planner.report(event, "retry")
        self.assertEqual(attempts, [30, 35, 50, 110, 410])

    def test_permanent_failure_is_not_retried(self):
        self.fault()
        event = self.planner.next_attempt(30)
        self.planner.report(event, "permanent")
        for now in range(31, 100):
            self.sample(now, mode="FAULT")
            self.assertIsNone(self.planner.next_attempt(now))

    def test_restart_requires_fresh_qualified_recovery(self):
        self.ledger.acknowledge("fault", "alert")
        self.planner = Planner(self.ledger, 100)
        self.planner.evaluator.evidence.connection(True, 100)
        self.assertIsNone(self.planner.next_attempt(100))
        for now in range(100, 130):
            self.sample(now)
            self.assertIsNone(self.planner.next_attempt(now))
        self.sample(130)
        self.assertEqual(self.planner.next_attempt(130),
                         ("fault", "recovery"))

    def test_server_cooldown_delays_delivery(self):
        self.fault()
        event = self.planner.next_attempt(30)
        self.planner.report(event, "retry", now=30, retry_after=120)
        for now in range(31, 150):
            self.sample(now, mode="FAULT")
            self.assertIsNone(self.planner.next_attempt(now))
        self.sample(150, mode="FAULT")
        self.assertEqual(self.planner.next_attempt(150), event)

    def test_missing_evidence_cancels_pending_delivery(self):
        self.fault()
        event = self.planner.next_attempt(30)
        self.planner.report(event, "retry")
        self.planner.evaluator.evidence.connection(False, 31)
        self.assertIsNone(self.planner.next_attempt(35))
        self.assertEqual(self.planner.candidates, [])
