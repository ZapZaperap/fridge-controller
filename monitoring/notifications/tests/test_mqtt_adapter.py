from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mqtt_adapter import MQTTAdapter, ONLINE_TOPIC, STATUS_TOPIC
from planning import Planner
from state import Ledger

NORMAL = (
    Path(__file__).resolve().parents[2] / "telegraf/tests/fixtures/normal.json"
).read_bytes()


class MQTTAdapterTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        ledger = Ledger(Path(folder.name) / "state.json", "session-a")
        self.planner = Planner(ledger, 0)
        self.now = 0
        self.client = Mock()
        self.client.subscribe.return_value = (0, 1)
        self.adapter = MQTTAdapter(
            self.planner, threading.RLock(),
            clock=lambda: self.now, client=self.client)

    def subscribed(self):
        self.adapter.on_connect(self.client, None, None, 0, None)
        self.adapter.on_subscribe(self.client, None, 1, [1, 1], None)

    def message(self, payload=NORMAL, *, retained=False, topic=STATUS_TOPIC):
        message = SimpleNamespace(
            payload=payload, retain=retained, topic=topic)
        self.adapter.on_message(self.client, None, message)

    def test_start_configures_credentials_without_publishing(self):
        self.adapter.start("127.0.0.1", 1883, "test-user", "dummy-password")
        self.client.connect_async.assert_called_once_with(
            "127.0.0.1", 1883, keepalive=30)
        self.client.loop_start.assert_called_once()
        self.client.publish.assert_not_called()

    def test_subscription_acknowledgement_required(self):
        self.adapter.on_connect(self.client, None, None, 0, None)
        self.message()
        self.assertIsNone(self.planner.evaluator.evidence.current(0))
        self.client.subscribe.assert_called_once_with(
            [(STATUS_TOPIC, 1), (ONLINE_TOPIC, 1)])
        self.adapter.on_subscribe(self.client, None, 1, [1, 1], None)
        self.message()
        self.assertIsNotNone(self.planner.evaluator.evidence.current(0))

    def test_subscription_denial_keeps_evidence_unavailable(self):
        self.adapter.on_subscribe(self.client, None, 1, [1, 128], None)
        self.message()
        self.assertIsNone(self.planner.evaluator.evidence.current(0))

    def test_retained_status_is_ignored(self):
        self.subscribed()
        self.message(retained=True)
        self.assertIsNone(self.planner.evaluator.evidence.current(0))

    def test_invalid_payloads_do_not_refresh_status(self):
        self.subscribed()
        for payload in (b"{}", b"\xff", b"x" * 8193):
            self.message(payload)
        self.assertEqual(self.adapter.invalid_messages, 3)
        self.assertIsNone(self.planner.evaluator.evidence.current(0))

    def test_online_and_disconnect_invalidate_status(self):
        self.subscribed()
        self.message()
        self.message(b"false", topic=ONLINE_TOPIC)
        self.assertIsNone(self.planner.evaluator.evidence.current(0))
        self.message(b"true", topic=ONLINE_TOPIC)
        self.message()
        self.adapter.on_disconnect(self.client, None, None, 1, None)
        self.assertIsNone(self.planner.evaluator.evidence.current(0))

    def test_reconnect_does_not_reuse_old_status(self):
        self.subscribed()
        self.message()
        self.adapter.on_disconnect(self.client, None, None, 1, None)
        self.subscribed()
        self.message(retained=True)
        self.assertIsNone(self.planner.evaluator.evidence.current(0))
