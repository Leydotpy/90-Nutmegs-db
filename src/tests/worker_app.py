"""Explicit test-only tasks for exercising prefork concurrency and warm shutdown."""

import os
import time
from pathlib import Path

from kombu import Queue

from config.jobs import app
from config.telemetry import correlation_id

folder = Path(os.environ["TEST_DRAIN_DIR"])
queue = os.environ["TEST_DRAIN_QUEUE"]
app.conf.update(task_default_queue=queue, task_queues=(Queue(queue),))


@app.task(name="test.drain", bind=True)
def drain(self, number):
    (folder / f"{number}.started").write_text(self.request.headers["correlation_id_context"])
    deadline = time.monotonic() + 10
    while not (folder / "release").exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("Test release did not arrive")
        time.sleep(0.02)
    (folder / f"{number}.finished").touch()


if __name__ == "__main__":
    correlation_id.set(os.environ["TEST_DRAIN_ID"])
    for number in (1, 2):
        drain.delay(number)
