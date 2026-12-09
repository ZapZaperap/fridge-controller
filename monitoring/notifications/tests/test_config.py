from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import load_config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.password = self.folder / "mqtt-password"
        self.topic = self.folder / "ntfy-topic"
        self.password.write_text("dummy-password\n")
        self.topic.write_text("test-only-" + "a" * 32 + "\n")
        self.password.chmod(0o600)
        self.topic.chmod(0o600)
        template = (
            Path(__file__).resolve().parents[1] / "config.toml.example"
        ).read_text()
        self.text = template.replace(
            "/etc/fridge-notifications/mqtt-password", str(self.password)
        ).replace(
            "/etc/fridge-notifications/ntfy-topic", str(self.topic)
        ).replace(
            "/var/lib/fridge-notifications/state.json",
            str(self.folder / "state.json"),
        )
        self.path = self.folder / "config.toml"
        self.path.write_text(self.text)

    def test_load_without_exposing_secrets_in_repr(self):
        config = load_config(self.path)
        self.assertEqual(config.password, "dummy-password")
        self.assertEqual(config.port, 1883)
        self.assertNotIn(config.password, repr(config))
        self.assertNotIn(config.topic, repr(config))
        self.assertFalse(config.state_file.exists())

    def test_group_readable_secret_supported(self):
        self.password.chmod(0o640)
        load_config(self.path)

    def test_world_readable_secret_rejected(self):
        self.password.chmod(0o644)
        with self.assertRaises(ValueError):
            load_config(self.path)

    def test_secret_symlink_rejected(self):
        link = self.folder / "password-link"
        link.symlink_to(self.password)
        self.path.write_text(self.text.replace(str(self.password), str(link)))
        with self.assertRaises(ValueError):
            load_config(self.path)

    def test_invalid_secret_values(self):
        for value in ("", "first\nsecond", "a" * 4097):
            self.password.write_text(value)
            with self.subTest(length=len(value)), self.assertRaises(ValueError):
                load_config(self.path)

    def test_invalid_topic_rejected(self):
        self.topic.write_text("invalid/topic")
        with self.assertRaises(ValueError):
            load_config(self.path)

    def test_invalid_configuration_rejected(self):
        for text in (
            self.text.replace("port = 1883", "port = true"),
            self.text.replace("port = 1883", "port = 65536"),
            self.text.replace('host = "127.0.0.1"', 'host = ""'),
            self.text.replace(
                str(self.folder / "state.json"), "relative-state.json"),
            self.text + '\n[unexpected]\nvalue = "unused"\n',
        ):
            self.path.write_text(text)
            with self.subTest(), self.assertRaises(ValueError):
                load_config(self.path)
