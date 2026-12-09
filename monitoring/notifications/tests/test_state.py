from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from state import Ledger


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "state.json"

    def test_no_recovery_without_delivered_alert(self):
        ledger = Ledger(self.path, "session-a")
        self.assertEqual(ledger.pending({"fault": False}), [])
        self.assertEqual(ledger.pending({"fault": True}),
                         [("fault", "alert")])

    def test_acknowledgement_survives_monitor_restart(self):
        ledger = Ledger(self.path, "session-a")
        ledger.acknowledge("fault", "alert")
        restored = Ledger(self.path, "session-a")
        self.assertEqual(restored.pending({"fault": True}), [])
        self.assertEqual(restored.pending({"fault": False}),
                         [("fault", "recovery")])

    def test_recovery_clears_delivered_alert(self):
        ledger = Ledger(self.path, "session-a")
        ledger.acknowledge("fault", "alert")
        ledger.acknowledge("fault", "recovery")
        self.assertEqual(Ledger(self.path, "session-a").delivered, set())

    def test_new_controller_session_has_no_old_alerts(self):
        Ledger(self.path, "session-a").acknowledge("fault", "alert")
        ledger = Ledger(self.path, "session-b")
        self.assertEqual(ledger.pending({"fault": False}), [])
        self.assertEqual(ledger.pending({"fault": True}),
                         [("fault", "alert")])

    def test_unknown_evidence_does_not_replay_or_recover(self):
        ledger = Ledger(self.path, "session-a")
        ledger.acknowledge("fault", "alert")
        self.assertEqual(ledger.pending({"fault": None}), [])

    def test_state_is_private_and_temporary_files_are_removed(self):
        Ledger(self.path, "session-a").acknowledge("fault", "alert")
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_corrupt_state_is_rejected_without_overwriting(self):
        self.path.write_text("invalid")
        with self.assertRaises(ValueError):
            Ledger(self.path, "session-a")
        self.assertEqual(self.path.read_text(), "invalid")
