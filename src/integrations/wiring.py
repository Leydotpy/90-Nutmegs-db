"""The deployment allowlist is code-owned. New adapters need their service qualification."""

import os
from typing import Literal

from django.core.exceptions import ImproperlyConfigured

from config import environment as env
from integrations.commands import CommandTransport
from integrations.control import ControlTransport
from integrations.ports import EventConsumer, EventPublisher

type PortName = Literal["events", "processing", "storage", "live"]


def production_adapter(
    name: PortName,
) -> EventPublisher | EventConsumer | ControlTransport | CommandTransport:
    if name == "events":
        from integrations.broka import configured_publisher, configured_reader

        mode = env.value("EVENT_MODE")
        if mode == "publish":
            return configured_publisher()
        if mode == "consume":
            return configured_reader(env.value("EVENT_SUBSCRIPTION"))
        raise env.invalid("EVENT_MODE", "requires publish or consume")
    # Register each remaining adapter in its owning concern.
    # Never load arbitrary Python paths or fall back to the lightweight runtime queue.
    raise ImproperlyConfigured(f"No qualified service adapter for {name}")


def check_required_adapters() -> None:
    raw = os.environ.get("GREENFIELD_REQUIRED_SERVICE_PORTS", "")
    if not raw:
        return
    for token in raw.split(","):
        requested = token.strip()
        match requested:
            case "events" | "processing" | "storage" | "live":
                production_adapter(requested)
            case _:
                raise env.invalid("REQUIRED_SERVICE_PORTS", "contains an unknown service port")
