"""Validate controller status and derive alert conditions without I/O."""

import json
import math

MODES = {"STARTUP", "NORMAL", "FAULT",
         "DEGRADED_AIR", "DEGRADED_KEG_ONLY"}
STATUS_CONDITIONS = ("fault", "degraded", "command_failures", "output_mismatch")


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def parse_status(payload: str) -> dict:
    """Reject incomplete or invalid status; tolerate additional fields."""
    try:
        status = json.loads(payload)
    except (ValueError, TypeError):
        raise ValueError("Invalid controller status JSON") from None
    if not isinstance(status, dict):
        raise ValueError("Controller status must be an object")

    required = {
        "mode", "reason", "setpoint", "output_requested", "output_actual",
        "keg_sensor_age", "air_sensor_age", "air_safety_active",
        "mqtt_connected", "shelly_command_failures",
    }
    if not required <= status.keys():
        raise ValueError("Incomplete controller status")
    if not isinstance(status["mode"], str) or status["mode"] not in MODES:
        raise ValueError("Unknown controller mode")
    if not isinstance(status["reason"], str) or not status["reason"]:
        raise ValueError("Invalid controller reason")
    if not number(status["setpoint"]):
        raise ValueError("Invalid controller setpoint")
    for key in ("output_requested", "air_safety_active", "mqtt_connected"):
        if type(status[key]) is not bool:
            raise ValueError("Invalid controller boolean")
    actual = status["output_actual"]
    if actual is not None and type(actual) is not bool:
        raise ValueError("Invalid actual output")
    for key in ("keg_sensor_age", "air_sensor_age"):
        age = status[key]
        if age is not None and (not number(age) or age < 0):
            raise ValueError("Invalid sensor age")
    failures = status["shelly_command_failures"]
    if type(failures) is not int or failures < 0:
        raise ValueError("Invalid command-failure count")
    return status


def conditions(status: dict | None, *, healthy: bool) -> dict:
    """None suspends status-derived timers when evidence is unavailable."""
    available = healthy and status is not None and status["mqtt_connected"]
    result = {"controller_health": not available}
    if not available:
        result.update(dict.fromkeys(STATUS_CONDITIONS, None))
        return result
    actual = status["output_actual"]
    result.update(
        fault=status["mode"] == "FAULT",
        degraded=status["mode"] in {"DEGRADED_AIR", "DEGRADED_KEG_ONLY"},
        command_failures=status["shelly_command_failures"] >= 3,
        output_mismatch=(
            None if actual is None else actual != status["output_requested"]
        ),
    )
    return result
