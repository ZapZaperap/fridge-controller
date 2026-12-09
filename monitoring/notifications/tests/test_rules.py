"""Run with: python3 -m unittest discover -s monitoring/notifications/tests."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rules import Rule


class RuleTests(unittest.TestCase):
    def test_alert_boundary_and_no_repeats(self):
        rule = Rule(alert_after=30)
        self.assertIsNone(rule.observe(True, 0))
        self.assertIsNone(rule.observe(True, 29))
        self.assertEqual(rule.observe(True, 30), "alert")
        self.assertIsNone(rule.observe(True, 300))

    def test_brief_failure_is_ignored(self):
        rule = Rule(alert_after=30)
        rule.observe(True, 0)
        self.assertIsNone(rule.observe(False, 29))
        rule.observe(True, 40)
        self.assertIsNone(rule.observe(True, 69))
        self.assertEqual(rule.observe(True, 70), "alert")

    def test_recovery_requires_healthy_period(self):
        rule = Rule(alert_after=30)
        rule.observe(True, 0)
        rule.observe(True, 30)
        self.assertIsNone(rule.observe(False, 40))
        self.assertIsNone(rule.observe(False, 69))
        self.assertEqual(rule.observe(False, 70), "recovery")
        self.assertIsNone(rule.observe(False, 100))

    def test_recovery_flap_resets_timer(self):
        rule = Rule(alert_after=0)
        rule.observe(True, 0)
        rule.observe(False, 10)
        rule.observe(True, 20)
        rule.observe(False, 30)
        self.assertIsNone(rule.observe(False, 59))
        self.assertEqual(rule.observe(False, 60), "recovery")

    def test_no_recovery_without_qualified_alert(self):
        rule = Rule(alert_after=30)
        rule.observe(True, 0)
        self.assertIsNone(rule.observe(False, 10))
        self.assertIsNone(rule.observe(False, 100))

    def test_missing_evidence_resets_pending_alert(self):
        rule = Rule(alert_after=30)
        rule.observe(True, 0)
        rule.observe(None, 20)
        rule.observe(True, 100)
        self.assertIsNone(rule.observe(True, 129))
        self.assertEqual(rule.observe(True, 130), "alert")

    def test_missing_evidence_does_not_clear_alert(self):
        rule = Rule(alert_after=0)
        rule.observe(True, 0)
        rule.observe(False, 10)
        rule.observe(None, 20)
        self.assertTrue(rule.qualified)
        rule.observe(False, 100)
        self.assertIsNone(rule.observe(False, 129))
        self.assertEqual(rule.observe(False, 130), "recovery")

    def test_negative_duration_rejected(self):
        with self.assertRaises(ValueError):
            Rule(alert_after=-1)


if __name__ == "__main__":
    unittest.main()
