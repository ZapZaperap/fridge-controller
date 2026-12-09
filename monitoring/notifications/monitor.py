"""Run the independent fridge notification monitor."""

import argparse
import re
import signal
import subprocess
import sys
import threading
import time

from config import load_config
from mqtt_adapter import MQTTAdapter
from ntfy import NtfyClient
from planning import Planner
from state import Ledger
from worker import DeliveryWorker


def controller_session() -> str:
    result = subprocess.run(
        ["systemctl", "show", "fridge-controller.service",
         "--property=ActiveState", "--property=InvocationID"],
        capture_output=True, text=True, timeout=5,
    )
    properties = dict(
        line.split("=", 1) for line in result.stdout.splitlines()
        if "=" in line
    )
    session = properties.get("InvocationID", "")
    if (
        result.returncode != 0
        or properties.get("ActiveState") != "active"
        or not re.fullmatch(r"[0-9a-f]{32}", session)
        or session == "0" * 32
    ):
        raise RuntimeError("Active controller session required")
    return session


def run(config, session, stop):
    ledger = Ledger(config.state_file, session)
    planner = Planner(ledger, time.monotonic())
    lock = threading.RLock()
    adapter = MQTTAdapter(planner, lock)
    client = NtfyClient(config.topic)
    worker = DeliveryWorker(planner, client, lock)
    try:
        worker.start()
        adapter.start(
            config.host, config.port, config.username, config.password)
        while not stop.wait(1):
            if worker.failed.is_set():
                raise RuntimeError("Notification delivery worker failed")
            worker.step()
    finally:
        try:
            if not worker.stop():
                raise RuntimeError("Notification worker did not stop in time")
        finally:
            adapter.stop()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", default="/etc/fridge-notifications/config.toml")
    parser.add_argument("--check-config", action="store_true")
    args = parser.parse_args(argv)
    previous_handlers = {}
    try:
        config = load_config(args.config)
        if args.check_config:
            print("Notification configuration valid")
            return 0
        session = controller_session()
        stop = threading.Event()
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous_handlers[signum] = signal.signal(
                signum, lambda *_: stop.set())
        run(config, session, stop)
        return 0
    except Exception:
        print(
            "Notification monitor failed; check configuration and service prerequisites",
            file=sys.stderr,
        )
        return 1
    finally:
        for signum, handler in previous_handlers.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    raise SystemExit(main())
