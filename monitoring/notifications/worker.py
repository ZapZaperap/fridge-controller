"""Separate HTTP delivery from regular condition evaluation."""

import queue
import threading
import time


class DeliveryWorker:
    def __init__(self, planner, client, lock, *, clock=time.monotonic):
        self.planner = planner
        self.client = client
        self.lock = lock
        self.clock = clock
        self.stopping = threading.Event()
        self.failed = threading.Event()
        self.busy = False
        self._queue = queue.Queue(maxsize=1)
        self._thread = threading.Thread(
            target=self._run, name="notification-delivery", daemon=True)

    def start(self):
        if self.stopping.is_set():
            raise RuntimeError("Cannot start a stopped delivery worker")
        self._thread.start()

    def step(self):
        """Call regularly from the monitor's main loop."""
        with self.lock:
            if self.stopping.is_set():
                return
            now = self.clock()
            self.planner.update(now)
            if self.busy:
                return
            event = self.planner.next_attempt(now)
            if event is not None:
                self.busy = True
                self._queue.put_nowait(event)

    def stop(self, timeout=6):
        self.stopping.set()
        if self._thread.ident is not None:
            self._thread.join(timeout=timeout)
        return not self._thread.is_alive()

    def _run(self):
        while not self.stopping.is_set():
            try:
                event = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                with self.lock:
                    self.planner.update(self.clock())
                    eligible = (
                        not self.stopping.is_set()
                        and event in self.planner.candidates
                    )
                if eligible:
                    # Never hold the shared state lock during HTTP.
                    result = self.client.send(event)
                    with self.lock:
                        self.planner.report(
                            event, result.outcome, now=self.clock(),
                            retry_after=result.retry_after,
                        )
            except Exception:
                # The runtime will report a fixed diagnostic and exit.
                # Do not retain or log exception text containing secrets.
                self.failed.set()
                self.stopping.set()
            finally:
                with self.lock:
                    self.busy = False
                self._queue.task_done()
