import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluator import Evaluator

NORMAL = json.loads((
    Path(__file__).resolve().parents[2] / "telegraf/tests/fixtures/normal.json"
).read_text())


class EvaluatorTests(unittest.TestCase):
    def make(self):
        evaluator = Evaluator(0)
        evaluator.evidence.connection(True, 0)
        return evaluator

    def sample(self, evaluator, now, **changes):
        status = {**NORMAL, **changes}
        evaluator.evidence.status_message(
            json.dumps(status), retained=False, now=now)
        return evaluator.tick(now)

    def test_fault_alert_once_then_normal_recovery(self):
        evaluator = self.make()
        events = []
        for now in range(61):
            events += self.sample(evaluator, now, mode="FAULT")
        self.assertEqual(events, [("fault", "alert")])
        for now in range(61, 92):
            events += self.sample(evaluator, now)
        self.assertEqual(events[-1], ("fault", "recovery"))
        self.assertEqual(len(events), 2)

    def test_degraded_mode_changes_keep_one_timer(self):
        evaluator = self.make()
        events = []
        for now in range(301):
            mode = "DEGRADED_AIR" if now % 2 else "DEGRADED_KEG_ONLY"
            events += self.sample(evaluator, now, mode=mode)
        self.assertEqual(events, [("degraded", "alert")])

    def test_fault_does_not_recover_degraded_alert(self):
        evaluator = self.make()
        for now in range(301):
            self.sample(evaluator, now, mode="DEGRADED_AIR")
        events = []
        for now in range(301, 362):
            events += self.sample(evaluator, now, mode="FAULT")
        self.assertNotIn(("degraded", "recovery"), events)
        self.assertIn(("fault", "alert"), events)

    def test_health_alert_has_no_second_delay(self):
        evaluator = self.make()
        self.sample(evaluator, 0)
        self.assertEqual(evaluator.tick(59), [])
        self.assertEqual(evaluator.tick(60),
                         [("controller_health", "alert")])
        self.assertEqual(evaluator.tick(61), [])
        events = []
        for now in range(62, 93):
            events += self.sample(evaluator, now)
        self.assertEqual(events, [("controller_health", "recovery")])

    def test_status_gap_cannot_recover_fault(self):
        evaluator = self.make()
        for now in range(31):
            self.sample(evaluator, now, mode="FAULT")
        self.sample(evaluator, 31)
        self.assertNotIn(("fault", "recovery"), evaluator.tick(61))
        self.assertTrue(evaluator.rules["fault"].qualified)

    def test_command_failure_counter_reset(self):
        evaluator = self.make()
        events = []
        for now in range(31):
            events += self.sample(evaluator, now, shelly_command_failures=3)
        for now in range(31, 62):
            events += self.sample(evaluator, now, shelly_command_failures=0)
        self.assertEqual(events, [
            ("command_failures", "alert"),
            ("command_failures", "recovery"),
        ])

    def test_unknown_output_does_not_recover_mismatch(self):
        evaluator = self.make()
        for now in range(181):
            self.sample(evaluator, now, output_actual=False)
        events = []
        for now in range(181, 242):
            events += self.sample(evaluator, now, output_actual=None)
        self.assertEqual(events, [])
        self.assertTrue(evaluator.rules["output_mismatch"].qualified)
