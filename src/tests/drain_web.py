"""Exercise real concurrent HTTP and drain an in-flight database-backed request."""

import argparse
import json
import os
import signal
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import ProxyHandler, Request, build_opener

import psycopg


def verify(address, terminate):
    def ready():
        opener = build_opener(ProxyHandler({}))
        request = Request(f"http://{address}/health/ready/", headers={"Host": "auth.example.org"})
        with opener.open(request, timeout=8) as response:
            assert response.status == 200 and json.load(response) == {"status": "ready"}

    with ThreadPoolExecutor(max_workers=6) as clients:
        list(clients.map(lambda _: ready(), range(12)))
        with psycopg.connect() as lock, psycopg.connect(autocommit=True) as monitor:
            lock.execute("LOCK TABLE identity_user IN ACCESS EXCLUSIVE MODE")
            inflight = clients.submit(ready)
            try:
                deadline = time.monotonic() + 1.5
                while not monitor.execute("""
                    SELECT EXISTS (SELECT 1 FROM pg_stat_activity
                      WHERE application_name='nutmegs-web' AND wait_event_type='Lock')
                """).fetchone()[0]:
                    if time.monotonic() >= deadline:
                        raise AssertionError("Web request did not reach the database lock")
                    time.sleep(0.02)
                terminate()
            finally:
                lock.rollback()
            inflight.result(timeout=8)
    print("12 concurrent requests succeeded; the in-flight request finished after SIGTERM")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("address")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--container")
    group.add_argument("--pid", type=int)
    args = parser.parse_args()
    if args.container:

        def terminate():
            subprocess.run(
                ["docker", "kill", "--signal=TERM", args.container], check=True, capture_output=True
            )
    else:

        def terminate():
            os.kill(args.pid, signal.SIGTERM)

    verify(args.address, terminate)
