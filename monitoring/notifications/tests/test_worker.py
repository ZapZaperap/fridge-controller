import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ntfy import Result
from planning import Planner
from state import Ledger
from worker import DeliveryWorker

NORMAL = json.loads((
    Path(__file__).resolve().parents[2] / "telegraf/tests/fixtures/normal.json"
).read_text())


class WorkerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ledger = Ledger(Path(folder.name) / "state.json", "session-a")
        self.planner = Planner(self.ledger, 0)
        self.lock = threading.RLock()
        self.now = 30
        self.planner.evaluator.evidence.connection(True, 0)
        for now in range(31):
            self.sample(now, mode="FAULT")
            self.planner.update(now)
        self.client = Mock()
        self.client.send.return_value = Result("success")
        self.worker = DeliveryWorker(
            self.planner, self.client, self.lock, clock=lambda: self.now)
        self.addCleanup(self.worker.stop)

    def sample(self, now, **changes):
        with self.lock:
            self.planner.evaluator.evidence.status_message(
                json.dumps({**NORMAL, **changes}),
                retained=False, now=now)

    def wait_for(self, predicate):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            with self.lock:
                if predicate():
                    return
            time.sleep(0.01)
        self.fail("Worker condition timed out")

    def test_success_is_acknowledged_once(self):
        self.worker.start()
        self.worker.step()
        self.wait_for(lambda: "fault" in self.ledger.delivered)
        self.now = 40
        self.sample(40, mode="FAULT")
        self.worker.step()
        self.client.send.assert_called_once_with(("fault", "alert"))

    def test_http_does_not_block_evaluation_or_mqtt_updates(self):
        entered = threading.Event()
        release = threading.Event()

        def slow_send(event):
            entered.set()
            if not release.wait(timeout=2):
                raise RuntimeError("Test sender was not released")
            return Result("success")

        self.client.send.side_effect = slow_send
        self.worker.start()
        try:
            self.worker.step()
            self.assertTrue(entered.wait(timeout=1))
            self.now = 100
            self.worker.step()
            self.assertTrue(
                self.planner.evaluator.rules["controller_health"].qualified)
            self.now = 101
            self.sample(101)
            self.worker.step()
            self.assertIsNotNone(
                self.planner.evaluator.evidence.current(101))
            self.client.send.assert_called_once()
        finally:
            release.set()
        self.wait_for(lambda: not self.worker.busy)

    def test_obsolete_queued_alert_is_not_sent(self):
        self.worker.step()
        self.now = 31
        self.sample(31)
        self.worker.start()
        self.wait_for(lambda: not self.worker.busy)
        self.client.send.assert_not_called()
        self.assertEqual(self.ledger.delivered, set())

    def test_unexpected_failure_sets_flag_without_acknowledgement(self):
        self.client.send.side_effect = RuntimeError("dummy-secret-topic")
        self.worker.start()
        self.worker.step()
        self.assertTrue(self.worker.failed.wait(timeout=1))
        self.assertEqual(self.ledger.delivered, set())
        self.assertTrue(self.worker.stop())
