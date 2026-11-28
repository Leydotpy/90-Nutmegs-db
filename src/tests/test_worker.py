import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.test import SimpleTestCase


class WorkerTests(SimpleTestCase):
    def test_two_real_tasks_finish_during_warm_shutdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            correlation = str(uuid4())
            env = {
                **os.environ,
                "TEST_DRAIN_QUEUE": f"test-{correlation}",
                "TEST_DRAIN_DIR": tmp,
                "TEST_DRAIN_ID": correlation,
            }
            command = [
                sys.executable,
                "-m",
                "celery",
                "-A",
                "tests.worker_app:app",
                "--quiet",
                "worker",
                "--concurrency=2",
                "--without-gossip",
                "--without-mingle",
                "--without-heartbeat",
            ]
            p = subprocess.Popen(
                command,
                cwd=settings.BASE_DIR,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                subprocess.run(
                    [sys.executable, "-m", "tests.worker_app"],
                    cwd=settings.BASE_DIR,
                    env=env,
                    check=True,
                    timeout=10,
                    capture_output=True,
                )
                deadline = time.monotonic() + 12
                while len(list(root.glob("*.started"))) != 2:
                    self.assertIsNone(p.poll())
                    self.assertLess(
                        time.monotonic(), deadline, "Two tasks did not run concurrently"
                    )
                    time.sleep(0.05)
                p.terminate()
                time.sleep(0.15)
                self.assertIsNone(p.poll())
                (root / "release").touch()
                self.assertEqual(p.wait(timeout=15), 0)
                self.assertEqual(len(list(root.glob("*.finished"))), 2)
                for path in root.glob("*.started"):
                    self.assertEqual(path.read_text(), correlation)
            finally:
                (root / "release").touch()
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGKILL)
                p.wait()
