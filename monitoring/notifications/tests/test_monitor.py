import contextlib
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import monitor


class MonitorTests(unittest.TestCase):
    def test_active_controller_session(self):
        result = SimpleNamespace(
            returncode=0,
            stdout="ActiveState=active\nInvocationID=" + "a" * 32 + "\n",
        )
        with patch.object(monitor.subprocess, "run", return_value=result):
            self.assertEqual(monitor.controller_session(), "a" * 32)

    def test_inactive_missing_and_invalid_sessions_rejected(self):
        for state, session, code in (
            ("inactive", "a" * 32, 0),
            ("activating", "a" * 32, 0),
            ("active", "", 0),
            ("active", "0" * 32, 0),
            ("active", "invalid", 0),
            ("active", "a" * 32, 1),
        ):
            result = SimpleNamespace(
                returncode=code,
                stdout=f"ActiveState={state}\nInvocationID={session}\n",
            )
            with self.subTest(state=state, session=session, code=code):
                with patch.object(
                    monitor.subprocess, "run", return_value=result
                ), self.assertRaises(RuntimeError):
                    monitor.controller_session()

    def test_config_check_does_not_query_systemd_or_start_runtime(self):
        output = io.StringIO()
        with patch.object(monitor, "load_config"), \
             patch.object(monitor, "controller_session") as session, \
             patch.object(monitor, "run") as runtime, \
             contextlib.redirect_stdout(output):
            self.assertEqual(monitor.main(["--check-config"]), 0)
        session.assert_not_called()
        runtime.assert_not_called()
        self.assertIn("configuration valid", output.getvalue())

    def test_error_output_withholds_exception_details(self):
        output = io.StringIO()
        with patch.object(
            monitor, "load_config", side_effect=ValueError("dummy-secret")
        ), contextlib.redirect_stderr(output):
            self.assertEqual(monitor.main([]), 1)
        self.assertNotIn("dummy-secret", output.getvalue())

    def test_runtime_starts_steps_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as folder:
            config = SimpleNamespace(
                state_file=Path(folder) / "state.json",
                host="127.0.0.1", port=1883, username="test-user",
                password="dummy-password", topic="test-only-" + "a" * 32,
            )
            stop = Mock()
            stop.wait.side_effect = [False, True]
            with patch.object(monitor, "MQTTAdapter") as adapter, \
                 patch.object(monitor, "NtfyClient"), \
                 patch.object(monitor, "DeliveryWorker") as worker:
                worker.return_value.failed.is_set.return_value = False
                worker.return_value.stop.return_value = True
                monitor.run(config, "a" * 32, stop)
                worker.return_value.start.assert_called_once()
                worker.return_value.step.assert_called_once()
                worker.return_value.stop.assert_called_once()
                adapter.return_value.start.assert_called_once_with(
                    "127.0.0.1", 1883, "test-user", "dummy-password")
                adapter.return_value.stop.assert_called_once()

    def test_startup_failure_still_cleans_up(self):
        with tempfile.TemporaryDirectory() as folder:
            config = SimpleNamespace(
                state_file=Path(folder) / "state.json",
                host="127.0.0.1", port=1883, username="test-user",
                password="dummy-password", topic="test-only-" + "a" * 32,
            )
            with patch.object(monitor, "MQTTAdapter") as adapter, \
                 patch.object(monitor, "NtfyClient"), \
                 patch.object(monitor, "DeliveryWorker") as worker:
                adapter.return_value.start.side_effect = RuntimeError("test")
                worker.return_value.stop.return_value = True
                with self.assertRaises(RuntimeError):
                    monitor.run(config, "a" * 32, Mock())
                worker.return_value.stop.assert_called_once()
                adapter.return_value.stop.assert_called_once()
