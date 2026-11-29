"""The reviewed v1 event routes and workload identities. Nothing here configures a network."""

from dataclasses import asdict, dataclass
from types import MappingProxyType

from nutmegs.contracts.v1 import services_pb2 as wire

VERSION = 1
MAX_WIRE_BYTES = 65536
MAX_ATTEMPTS = 5
MAX_OBJECTS = 16
PROCESSORS = frozenset(
    {
        "processor.audio",
        "processor.video",
        "processor.image",
        "processor.speech",
        "processor.ai",
        "processor.discovery",
    }
)


READERS = MappingProxyType(
    {
        **dict.fromkeys(PROCESSORS, "django.jobs"),
        "storage": "django.media",
        "media.plane": "django.live",
    }
)


@dataclass(frozen=True)
class EventRule:
    payload: str
    aggregate: str
    producer: str
    audience: str
    scope: str
    tenant_scoped: bool = True


# "processor" resolves from the closed operation enum, never from an address supplied by a caller.
EVENTS = MappingProxyType(
    {
        "processing.job.submitted": EventRule(
            "job_submitted", "job", "django.jobs", "processor", "job.submit"
        ),
        "processing.job.cancel_requested": EventRule(
            "job_cancel_requested", "job", "django.jobs", "processor", "job.cancel"
        ),
        "processing.attempt.finished": EventRule(
            "job_result", "attempt", "processor", "django.jobs", "job.result"
        ),
        "identity.lifecycle.changed": EventRule(
            "identity_lifecycle",
            "user",
            "django.identity",
            "identity.lifecycle",
            "identity.publish",
            False,
        ),
        "live.broadcast.changed": EventRule(
            "live_changed", "broadcast", "media.plane", "django.live", "live.publish"
        ),
        "live.recording.completed": EventRule(
            "recording_completed", "broadcast", "media.plane", "django.live", "live.publish"
        ),
    }
)


def capability_owner(operation: int) -> str:
    # Operation families are part of the v1 registry. New families require explicit review.
    name = wire.Operation.Name(operation).split("_", 1)[0].lower()
    if name == "storage":
        return "storage"
    if name == "live":
        return "media.plane"
    return f"processor.{name}"


def published_registry() -> dict:
    return {
        "package": wire.DESCRIPTOR.package,
        "schema_version": VERSION,
        "events": {name: asdict(rule) for name, rule in EVENTS.items()},
        "operations": {
            wire.Operation.Name(op): {
                "number": op,
                "owner": capability_owner(op),
                "profile_versions": [1],
            }
            for op in wire.Operation.values()
            if op != wire.OPERATION_UNSPECIFIED
        },
        "control_readers": dict(READERS),
    }
