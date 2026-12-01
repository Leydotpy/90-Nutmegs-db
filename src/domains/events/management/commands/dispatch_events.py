import asyncio
import json
import signal

from django.core.management.base import BaseCommand

from domains.events.outbox import dispatch_one
from integrations.broka import configured_publisher


class Command(BaseCommand):
    help = "Dispatch committed events for the configured producer, audience and tenant."

    def add_arguments(self, parser):
        parser.add_argument(
            "--once", action="store_true", help="Process at most one available event."
        )

    def handle(self, *args, **options):
        publisher = configured_publisher()

        if options["once"]:
            worked = asyncio.run(dispatch_one(publisher.route, publisher))
            self.stdout.write(json.dumps({"attempted": worked}))
            return

        async def run():
            stopped = asyncio.Event()
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.add_signal_handler(sig, stopped.set)
            try:
                while not stopped.is_set():
                    worked = await dispatch_one(publisher.route, publisher)
                    if not worked:
                        try:
                            await asyncio.wait_for(stopped.wait(), timeout=1)
                        except TimeoutError:
                            pass
            finally:
                for sig in (signal.SIGINT, signal.SIGTERM):
                    loop.remove_signal_handler(sig)

        asyncio.run(run())
