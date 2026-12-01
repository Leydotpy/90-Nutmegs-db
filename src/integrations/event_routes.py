"""A broker ACL binds one physical stream to one producer, audience and ownership scope."""

import re
from dataclasses import dataclass
from uuid import UUID

from integrations.registry import EVENTS, PROCESSORS
from integrations.validation import MachinePeer


def subscriber_name(name: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9.-]{0,47}", name):
        raise ValueError("Invalid event subscription")
    return name


def matches_service(registered: str, actual: str) -> bool:
    if registered == "processor":
        return actual in PROCESSORS
    return actual == registered


@dataclass(frozen=True)
class EventRoute:
    producer: str
    audience: str
    tenant: UUID | None

    @property
    def peer(self) -> MachinePeer:
        scopes = frozenset(
            rule.scope
            for rule in EVENTS.values()
            if rule.tenant_scoped == (self.tenant is not None)
            and matches_service(rule.producer, self.producer)
            and matches_service(rule.audience, self.audience)
        )
        if not scopes or self.tenant is not None and self.tenant.int == 0:
            raise ValueError("Unknown event route")
        return MachinePeer(
            self.producer,
            self.audience,
            scopes,
            frozenset({str(self.tenant)}) if self.tenant else frozenset(),
        )

    @property
    def key(self) -> str:
        return f"nutmegs.v1:{self.producer}:{self.audience}:{self.tenant or 'global'}"
