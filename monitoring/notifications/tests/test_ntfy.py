from email.utils import formatdate
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ntfy import NtfyClient, retry_delay


class NtfyTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.code = 200
        self.retry_after = None
        test = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                test.requests.append((self.path, body, self.headers["Title"]))
                self.send_response(test.code)
                if test.retry_after is not None:
                    self.send_header("Retry-After", test.retry_after)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)
        self.topic = "test-only-" + "a" * 32
        self.client = NtfyClient(
            self.topic,
            connection_factory=lambda: http.client.HTTPConnection(
                "127.0.0.1", self.server.server_port, timeout=5),
        )

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def test_message_and_recovery(self):
        self.assertEqual(self.client.send(("fault", "alert")).outcome, "success")
        self.assertEqual(self.requests[0][0], "/" + self.topic)
        self.assertEqual(self.requests[0][2], "Fridge alert")
        self.assertNotIn(self.topic.encode(), self.requests[0][1])
        self.client.send(("fault", "recovery"))
        self.assertIn(b"NORMAL", self.requests[1][1])

    def test_response_classification(self):
        for code, expected in (
            (204, "success"), (302, "permanent"), (400, "permanent"),
            (401, "permanent"), (403, "permanent"),
            (408, "retry"), (429, "retry"), (500, "retry"), (503, "retry"),
        ):
            self.code = code
            with self.subTest(code=code):
                self.assertEqual(
                    self.client.send(("fault", "alert")).outcome, expected)

    def test_rate_limit_cooldown(self):
        self.code = 429
        self.retry_after = "120"
        self.assertEqual(
            self.client.send(("fault", "alert")).retry_after, 120)
        self.retry_after = "invalid"
        self.assertEqual(
            self.client.send(("fault", "alert")).retry_after, 60)

    def test_timeout_does_not_expose_exception(self):
        with patch.object(
            self.client, "_connection_factory",
            side_effect=TimeoutError(self.topic),
        ):
            result = self.client.send(("fault", "alert"))
        self.assertEqual(result.outcome, "retry")
        self.assertNotIn(self.topic, repr(result))

    def test_retry_after_date_and_bounds(self):
        self.assertEqual(retry_delay(formatdate(1120, usegmt=True), 1000), 120)
        self.assertEqual(retry_delay("999999", 1000), 86400)
        self.assertIsNone(retry_delay("invalid", 1000))

    def test_invalid_topic_rejected(self):
        with self.assertRaises(ValueError):
            NtfyClient("invalid/topic")
