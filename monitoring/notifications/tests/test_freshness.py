from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from freshness import Evidence

NORMAL = (
    Path(__file__).resolve().parents[2] / "telegraf/tests/fixtures/normal.json"
).read_text()


class FreshnessTests(unittest.TestCase):
    def live(self):
        evidence = Evidence(0)
        evidence.connection(True, 0)
        evidence.status_message(NORMAL, retained=False, now=0)
        return evidence

    def test_startup_grace(self):
        evidence = Evidence(0)
        self.assertFalse(evidence.health_overdue(59))
        self.assertTrue(evidence.health_overdue(60))

    def test_retained_messages_do_not_establish_health(self):
        evidence = Evidence(0)
        evidence.connection(True, 0)
        evidence.online_message("true", retained=True, now=10)
        evidence.status_message(NORMAL, retained=True, now=10)
        self.assertIsNone(evidence.current(10))
        self.assertTrue(evidence.health_overdue(60))

    def test_stale_status_is_suspended_before_health_alert(self):
        evidence = self.live()
        self.assertIsNotNone(evidence.current(29))
        self.assertIsNone(evidence.current(30))
        self.assertFalse(evidence.health_overdue(59))
        self.assertTrue(evidence.health_overdue(60))

    def test_live_status_renews_health(self):
        evidence = self.live()
        evidence.status_message(NORMAL, retained=False, now=20)
        self.assertFalse(evidence.health_overdue(79))
        self.assertTrue(evidence.health_overdue(80))

    def test_invalid_status_does_not_refresh(self):
        evidence = self.live()
        with self.assertRaises(ValueError):
            evidence.status_message("{}", retained=False, now=20)
        self.assertTrue(evidence.health_overdue(60))

    def test_reconnect_requires_new_status(self):
        evidence = self.live()
        evidence.connection(False, 10)
        evidence.connection(True, 20)
        evidence.online_message("true", retained=False, now=20)
        evidence.status_message(NORMAL, retained=True, now=20)
        self.assertIsNone(evidence.current(20))
        self.assertTrue(evidence.health_overdue(60))
        evidence.status_message(NORMAL, retained=False, now=61)
        self.assertIsNotNone(evidence.current(61))
        self.assertFalse(evidence.health_overdue(61))

    def test_online_transition_requires_new_status(self):
        evidence = self.live()
        evidence.online_message("false", retained=False, now=10)
        evidence.status_message(NORMAL, retained=False, now=20)
        evidence.online_message("true", retained=False, now=21)
        self.assertIsNone(evidence.current(21))
        evidence.status_message(NORMAL, retained=False, now=22)
        self.assertIsNotNone(evidence.current(22))

    def test_offline_blocks_status_until_online(self):
        evidence = self.live()
        evidence.online_message("false", retained=False, now=10)
        evidence.status_message(NORMAL, retained=False, now=20)
        self.assertIsNone(evidence.current(20))
        self.assertTrue(evidence.health_overdue(60))
        evidence.online_message("true", retained=False, now=61)
        self.assertIsNone(evidence.current(61))
        evidence.status_message(NORMAL, retained=False, now=62)
        self.assertIsNotNone(evidence.current(62))


if __name__ == "__main__":
    unittest.main()
