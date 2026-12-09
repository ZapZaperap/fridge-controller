import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from status import conditions, parse_status

FIXTURES = Path(__file__).resolve().parents[2] / "telegraf/tests/fixtures"


class StatusTests(unittest.TestCase):
    def normal(self):
        return json.loads((FIXTURES / "normal.json").read_text())

    def test_existing_fixtures(self):
        for name in ("normal.json", "unknown.json"):
            parse_status((FIXTURES / name).read_text())

    def test_extra_fields_allowed(self):
        status = self.normal()
        status["future_field"] = {"ignored": True}
        parse_status(json.dumps(status))

    def test_invalid_messages(self):
        for payload in ("{", "[]", "null", "{}"):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                parse_status(payload)

    def test_invalid_field_types_and_ranges(self):
        for key, value in (
            ("mode", "OTHER"), ("mode", []), ("reason", ""),
            ("setpoint", True), ("setpoint", float("nan")),
            ("output_requested", "false"), ("output_actual", 0),
            ("air_safety_active", 0), ("mqtt_connected", "true"),
            ("keg_sensor_age", -1), ("air_sensor_age", float("inf")),
            ("shelly_command_failures", True),
            ("shelly_command_failures", -1),
        ):
            status = self.normal()
            status[key] = value
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    parse_status(json.dumps(status))

    def test_normal_conditions(self):
        result = conditions(self.normal(), healthy=True)
        self.assertTrue(all(value is False for value in result.values()))

    def test_fault_failures_and_unknown_output(self):
        status = parse_status((FIXTURES / "unknown.json").read_text())
        result = conditions(status, healthy=True)
        self.assertTrue(result["fault"])
        self.assertTrue(result["command_failures"])
        self.assertIsNone(result["output_mismatch"])

    def test_both_degraded_modes_share_condition(self):
        for mode in ("DEGRADED_AIR", "DEGRADED_KEG_ONLY"):
            status = self.normal()
            status["mode"] = mode
            self.assertTrue(conditions(status, healthy=True)["degraded"])

    def test_confirmed_mismatch(self):
        status = self.normal()
        status["output_actual"] = False
        self.assertTrue(conditions(status, healthy=True)["output_mismatch"])

    def test_unavailable_status_suspends_conditions(self):
        disconnected = self.normal()
        disconnected["mqtt_connected"] = False
        for status, healthy in (
            (None, False), (None, True),
            (self.normal(), False), (disconnected, True),
        ):
            result = conditions(status, healthy=healthy)
            self.assertTrue(result.pop("controller_health"))
            self.assertTrue(all(value is None for value in result.values()))


if __name__ == "__main__":
    unittest.main()
