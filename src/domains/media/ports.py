"""The application supplies trusted resolvers and storage bindings, never client evidence."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol
from uuid import UUID

from nutmegs.contracts.v1 import services_pb2 as wire

from .models import Access, Kind, Product, Role


class Conflict(Exception):
    """Stable rejection code. A retry may need a new intent."""


class Unavailable(Exception):
    """No verified answer. Keep the reservation and reconcile before allocating again."""


class Mismatch(Exception):
    """Positive evidence of an inconsistent or unsafe object."""


@dataclass(frozen=True)
class Upload:
    kind: Kind
    role: Role
    access: Access
    content_type: str
    size: int
    sha256: str
    source_id: UUID | None = None
    replace_id: UUID | None = None
    expected_revision: int | None = None


@dataclass(frozen=True)
class Reference:
    tenant_id: UUID
    asset_id: UUID
    revision: int
    object_id: UUID

    def message(self) -> wire.ObjectRevision:
        return wire.ObjectRevision(
            asset_id=str(self.asset_id), revision=self.revision, object_id=str(self.object_id)
        )


@dataclass(frozen=True)
class Ticket:
    id: UUID
    ref: Reference
    namespace: str
    product: Product
    resource: str | None = field(repr=False)
    content_type: str
    size: int
    created_at: datetime
    expires_at: datetime

    def upload(self) -> wire.StorageIntent:
        intent = wire.StorageIntent(
            object=self.ref.message(), use=wire.WRITE_INGRESS, max_bytes=self.size
        )
        intent.grant_until.FromDatetime(self.expires_at)
        return intent


@dataclass(frozen=True)
class Transfer:
    intent_id: UUID
    method: str
    expires_at: datetime
    url: str = field(repr=False)


@dataclass(frozen=True)
class Allocation:
    ref: Reference
    resource: str = field(repr=False)
    transfer: Transfer = field(repr=False)


@dataclass(frozen=True)
class Format:
    container: str
    codec: str = ""
    bitrate_kbps: int | None = None
    sample_rate_hz: int | None = None
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    language: str = ""


@dataclass(frozen=True)
class Evidence:
    """From the independent byte verifier. Neither the asserted digest nor an ETag is input."""

    ref: Reference
    resource: str = field(repr=False)
    generation: str
    evidence_id: UUID
    uploaded_at: datetime
    sha256: str
    size: int
    detected_type: str
    clean: bool
    private: bool
    media: Format


class Storage(Protocol):
    """Private, write-once ingress. Enforce the deadline across all calls per operation."""

    @property
    def namespace(self) -> str: ...

    def origin(self, product: Product) -> str: ...

    def issue(self, ticket: Ticket, *, timeout: float) -> Allocation: ...

    def locate(self, ticket: Ticket, *, timeout: float) -> str | None:
        """Resolve an ambiguous allocation by the original canonical request identity."""
        ...

    def inspect(self, ticket: Ticket, *, timeout: float) -> Evidence | None:
        """None means absent or incomplete. Neither implies deletion."""
        ...

    def remove(
        self, ticket: Ticket, generation: str | None, request_id: UUID, *, timeout: float
    ) -> bool:
        """Only return True after verifying the scoped tombstone and absence of all copies."""
        ...
