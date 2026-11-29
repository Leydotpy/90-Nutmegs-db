import datetime

from google.protobuf import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Operation(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    OPERATION_UNSPECIFIED: _ClassVar[Operation]
    AUDIO_PROBE: _ClassVar[Operation]
    AUDIO_NORMALISE: _ClassVar[Operation]
    AUDIO_EXTRACT: _ClassVar[Operation]
    AUDIO_WAVEFORM: _ClassVar[Operation]
    AUDIO_SEGMENT: _ClassVar[Operation]
    AUDIO_MIX: _ClassVar[Operation]
    VIDEO_PROBE: _ClassVar[Operation]
    VIDEO_ENCODE: _ClassVar[Operation]
    VIDEO_SEGMENT: _ClassVar[Operation]
    VIDEO_THUMBNAIL: _ClassVar[Operation]
    VIDEO_COMPOSE: _ClassVar[Operation]
    IMAGE_RESIZE: _ClassVar[Operation]
    IMAGE_OPTIMISE: _ClassVar[Operation]
    IMAGE_QUOTE_CARD: _ClassVar[Operation]
    SPEECH_TRANSCRIBE: _ClassVar[Operation]
    AI_SUMMARISE: _ClassVar[Operation]
    AI_TRANSLATE: _ClassVar[Operation]
    AI_EDITORIAL: _ClassVar[Operation]
    AI_EXTRACT_ENTITIES: _ClassVar[Operation]
    DISCOVERY_RANK: _ClassVar[Operation]
    DISCOVERY_SEARCH: _ClassVar[Operation]
    STORAGE_UPLOAD: _ClassVar[Operation]
    STORAGE_VERIFY: _ClassVar[Operation]
    STORAGE_DELIVER: _ClassVar[Operation]
    STORAGE_RECONCILE: _ClassVar[Operation]
    STORAGE_DELETE: _ClassVar[Operation]
    LIVE_SCHEDULE: _ClassVar[Operation]
    LIVE_ADMIT: _ClassVar[Operation]
    LIVE_SET_ROLE: _ClassVar[Operation]
    LIVE_STATUS: _ClassVar[Operation]

class JobState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    JOB_STATE_UNSPECIFIED: _ClassVar[JobState]
    QUEUED: _ClassVar[JobState]
    DISPATCHED: _ClassVar[JobState]
    ACCEPTED: _ClassVar[JobState]
    RUNNING: _ClassVar[JobState]
    SUCCEEDED: _ClassVar[JobState]
    FAILED: _ClassVar[JobState]
    CANCEL_REQUESTED: _ClassVar[JobState]
    CANCELLED: _ClassVar[JobState]
    EXPIRED: _ClassVar[JobState]

class Failure(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    FAILURE_UNSPECIFIED: _ClassVar[Failure]
    BAD_INPUT: _ClassVar[Failure]
    DENIED: _ClassVar[Failure]
    UNSUPPORTED: _ClassVar[Failure]
    UNAVAILABLE: _ClassVar[Failure]
    OVER_CAPACITY: _ClassVar[Failure]
    DEADLINE_EXCEEDED: _ClassVar[Failure]
    UNKNOWN_REFERENCE: _ClassVar[Failure]
    CONFLICT: _ClassVar[Failure]

class AccountState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ACCOUNT_STATE_UNSPECIFIED: _ClassVar[AccountState]
    ACTIVE: _ClassVar[AccountState]
    SUSPENDED: _ClassVar[AccountState]
    DELETION_PENDING: _ClassVar[AccountState]
    DELETED: _ClassVar[AccountState]

class LiveState(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    LIVE_STATE_UNSPECIFIED: _ClassVar[LiveState]
    SCHEDULED: _ClassVar[LiveState]
    ON_AIR: _ClassVar[LiveState]
    ENDED: _ClassVar[LiveState]
    INTERRUPTED: _ClassVar[LiveState]

class ArtifactKind(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    ARTIFACT_KIND_UNSPECIFIED: _ClassVar[ArtifactKind]
    AUDIO: _ClassVar[ArtifactKind]
    VIDEO: _ClassVar[ArtifactKind]
    IMAGE: _ClassVar[ArtifactKind]
    TRANSCRIPT: _ClassVar[ArtifactKind]
    DOCUMENT: _ClassVar[ArtifactKind]
    RANKED_IDS: _ClassVar[ArtifactKind]
    MANIFEST: _ClassVar[ArtifactKind]

class LiveRole(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    LIVE_ROLE_UNSPECIFIED: _ClassVar[LiveRole]
    LISTENER: _ClassVar[LiveRole]
    SPEAKER: _ClassVar[LiveRole]
    MODERATOR: _ClassVar[LiveRole]

class TransferUse(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    TRANSFER_USE_UNSPECIFIED: _ClassVar[TransferUse]
    WRITE_INGRESS: _ClassVar[TransferUse]
    READ_PREVIEW: _ClassVar[TransferUse]
    READ_STREAM: _ClassVar[TransferUse]
    READ_DOWNLOAD: _ClassVar[TransferUse]
OPERATION_UNSPECIFIED: Operation
AUDIO_PROBE: Operation
AUDIO_NORMALISE: Operation
AUDIO_EXTRACT: Operation
AUDIO_WAVEFORM: Operation
AUDIO_SEGMENT: Operation
AUDIO_MIX: Operation
VIDEO_PROBE: Operation
VIDEO_ENCODE: Operation
VIDEO_SEGMENT: Operation
VIDEO_THUMBNAIL: Operation
VIDEO_COMPOSE: Operation
IMAGE_RESIZE: Operation
IMAGE_OPTIMISE: Operation
IMAGE_QUOTE_CARD: Operation
SPEECH_TRANSCRIBE: Operation
AI_SUMMARISE: Operation
AI_TRANSLATE: Operation
AI_EDITORIAL: Operation
AI_EXTRACT_ENTITIES: Operation
DISCOVERY_RANK: Operation
DISCOVERY_SEARCH: Operation
STORAGE_UPLOAD: Operation
STORAGE_VERIFY: Operation
STORAGE_DELIVER: Operation
STORAGE_RECONCILE: Operation
STORAGE_DELETE: Operation
LIVE_SCHEDULE: Operation
LIVE_ADMIT: Operation
LIVE_SET_ROLE: Operation
LIVE_STATUS: Operation
JOB_STATE_UNSPECIFIED: JobState
QUEUED: JobState
DISPATCHED: JobState
ACCEPTED: JobState
RUNNING: JobState
SUCCEEDED: JobState
FAILED: JobState
CANCEL_REQUESTED: JobState
CANCELLED: JobState
EXPIRED: JobState
FAILURE_UNSPECIFIED: Failure
BAD_INPUT: Failure
DENIED: Failure
UNSUPPORTED: Failure
UNAVAILABLE: Failure
OVER_CAPACITY: Failure
DEADLINE_EXCEEDED: Failure
UNKNOWN_REFERENCE: Failure
CONFLICT: Failure
ACCOUNT_STATE_UNSPECIFIED: AccountState
ACTIVE: AccountState
SUSPENDED: AccountState
DELETION_PENDING: AccountState
DELETED: AccountState
LIVE_STATE_UNSPECIFIED: LiveState
SCHEDULED: LiveState
ON_AIR: LiveState
ENDED: LiveState
INTERRUPTED: LiveState
ARTIFACT_KIND_UNSPECIFIED: ArtifactKind
AUDIO: ArtifactKind
VIDEO: ArtifactKind
IMAGE: ArtifactKind
TRANSCRIPT: ArtifactKind
DOCUMENT: ArtifactKind
RANKED_IDS: ArtifactKind
MANIFEST: ArtifactKind
LIVE_ROLE_UNSPECIFIED: LiveRole
LISTENER: LiveRole
SPEAKER: LiveRole
MODERATOR: LiveRole
TRANSFER_USE_UNSPECIFIED: TransferUse
WRITE_INGRESS: TransferUse
READ_PREVIEW: TransferUse
READ_STREAM: TransferUse
READ_DOWNLOAD: TransferUse

class Capability(_message.Message):
    __slots__ = ("operation", "profile_version")
    OPERATION_FIELD_NUMBER: _ClassVar[int]
    PROFILE_VERSION_FIELD_NUMBER: _ClassVar[int]
    operation: Operation
    profile_version: int
    def __init__(self, operation: _Optional[_Union[Operation, str]] = ..., profile_version: _Optional[int] = ...) -> None: ...

class ObjectRevision(_message.Message):
    __slots__ = ("asset_id", "revision", "object_id")
    ASSET_ID_FIELD_NUMBER: _ClassVar[int]
    REVISION_FIELD_NUMBER: _ClassVar[int]
    OBJECT_ID_FIELD_NUMBER: _ClassVar[int]
    asset_id: str
    revision: int
    object_id: str
    def __init__(self, asset_id: _Optional[str] = ..., revision: _Optional[int] = ..., object_id: _Optional[str] = ...) -> None: ...

class Artifact(_message.Message):
    __slots__ = ("object", "sha256", "kind", "size_bytes", "duration_ms")
    OBJECT_FIELD_NUMBER: _ClassVar[int]
    SHA256_FIELD_NUMBER: _ClassVar[int]
    KIND_FIELD_NUMBER: _ClassVar[int]
    SIZE_BYTES_FIELD_NUMBER: _ClassVar[int]
    DURATION_MS_FIELD_NUMBER: _ClassVar[int]
    object: ObjectRevision
    sha256: str
    kind: ArtifactKind
    size_bytes: int
    duration_ms: int
    def __init__(self, object: _Optional[_Union[ObjectRevision, _Mapping]] = ..., sha256: _Optional[str] = ..., kind: _Optional[_Union[ArtifactKind, str]] = ..., size_bytes: _Optional[int] = ..., duration_ms: _Optional[int] = ...) -> None: ...

class Attempt(_message.Message):
    __slots__ = ("job_id", "attempt_id", "number", "capability")
    JOB_ID_FIELD_NUMBER: _ClassVar[int]
    ATTEMPT_ID_FIELD_NUMBER: _ClassVar[int]
    NUMBER_FIELD_NUMBER: _ClassVar[int]
    CAPABILITY_FIELD_NUMBER: _ClassVar[int]
    job_id: str
    attempt_id: str
    number: int
    capability: Capability
    def __init__(self, job_id: _Optional[str] = ..., attempt_id: _Optional[str] = ..., number: _Optional[int] = ..., capability: _Optional[_Union[Capability, _Mapping]] = ...) -> None: ...

class JobSubmitted(_message.Message):
    __slots__ = ("attempt", "idempotency_key", "inputs", "deadline")
    ATTEMPT_FIELD_NUMBER: _ClassVar[int]
    IDEMPOTENCY_KEY_FIELD_NUMBER: _ClassVar[int]
    INPUTS_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_FIELD_NUMBER: _ClassVar[int]
    attempt: Attempt
    idempotency_key: str
    inputs: _containers.RepeatedCompositeFieldContainer[ObjectRevision]
    deadline: _timestamp_pb2.Timestamp
    def __init__(self, attempt: _Optional[_Union[Attempt, _Mapping]] = ..., idempotency_key: _Optional[str] = ..., inputs: _Optional[_Iterable[_Union[ObjectRevision, _Mapping]]] = ..., deadline: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class JobCancelRequested(_message.Message):
    __slots__ = ("attempt",)
    ATTEMPT_FIELD_NUMBER: _ClassVar[int]
    attempt: Attempt
    def __init__(self, attempt: _Optional[_Union[Attempt, _Mapping]] = ...) -> None: ...

class JobResult(_message.Message):
    __slots__ = ("attempt", "state", "outputs", "failure", "retryable", "completed_at", "build_id")
    ATTEMPT_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    OUTPUTS_FIELD_NUMBER: _ClassVar[int]
    FAILURE_FIELD_NUMBER: _ClassVar[int]
    RETRYABLE_FIELD_NUMBER: _ClassVar[int]
    COMPLETED_AT_FIELD_NUMBER: _ClassVar[int]
    BUILD_ID_FIELD_NUMBER: _ClassVar[int]
    attempt: Attempt
    state: JobState
    outputs: _containers.RepeatedCompositeFieldContainer[Artifact]
    failure: Failure
    retryable: bool
    completed_at: _timestamp_pb2.Timestamp
    build_id: str
    def __init__(self, attempt: _Optional[_Union[Attempt, _Mapping]] = ..., state: _Optional[_Union[JobState, str]] = ..., outputs: _Optional[_Iterable[_Union[Artifact, _Mapping]]] = ..., failure: _Optional[_Union[Failure, str]] = ..., retryable: _Optional[bool] = ..., completed_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., build_id: _Optional[str] = ...) -> None: ...

class IdentityLifecycle(_message.Message):
    __slots__ = ("state",)
    STATE_FIELD_NUMBER: _ClassVar[int]
    state: AccountState
    def __init__(self, state: _Optional[_Union[AccountState, str]] = ...) -> None: ...

class LiveChanged(_message.Message):
    __slots__ = ("state",)
    STATE_FIELD_NUMBER: _ClassVar[int]
    state: LiveState
    def __init__(self, state: _Optional[_Union[LiveState, str]] = ...) -> None: ...

class RecordingCompleted(_message.Message):
    __slots__ = ("attempt_id", "recording")
    ATTEMPT_ID_FIELD_NUMBER: _ClassVar[int]
    RECORDING_FIELD_NUMBER: _ClassVar[int]
    attempt_id: str
    recording: Artifact
    def __init__(self, attempt_id: _Optional[str] = ..., recording: _Optional[_Union[Artifact, _Mapping]] = ...) -> None: ...

class Event(_message.Message):
    __slots__ = ("event_id", "type", "schema_version", "occurred_at", "producer", "correlation_id", "causation_id", "aggregate_type", "aggregate_id", "aggregate_version", "tenant_id", "job_submitted", "job_cancel_requested", "job_result", "identity_lifecycle", "live_changed", "recording_completed")
    EVENT_ID_FIELD_NUMBER: _ClassVar[int]
    TYPE_FIELD_NUMBER: _ClassVar[int]
    SCHEMA_VERSION_FIELD_NUMBER: _ClassVar[int]
    OCCURRED_AT_FIELD_NUMBER: _ClassVar[int]
    PRODUCER_FIELD_NUMBER: _ClassVar[int]
    CORRELATION_ID_FIELD_NUMBER: _ClassVar[int]
    CAUSATION_ID_FIELD_NUMBER: _ClassVar[int]
    AGGREGATE_TYPE_FIELD_NUMBER: _ClassVar[int]
    AGGREGATE_ID_FIELD_NUMBER: _ClassVar[int]
    AGGREGATE_VERSION_FIELD_NUMBER: _ClassVar[int]
    TENANT_ID_FIELD_NUMBER: _ClassVar[int]
    JOB_SUBMITTED_FIELD_NUMBER: _ClassVar[int]
    JOB_CANCEL_REQUESTED_FIELD_NUMBER: _ClassVar[int]
    JOB_RESULT_FIELD_NUMBER: _ClassVar[int]
    IDENTITY_LIFECYCLE_FIELD_NUMBER: _ClassVar[int]
    LIVE_CHANGED_FIELD_NUMBER: _ClassVar[int]
    RECORDING_COMPLETED_FIELD_NUMBER: _ClassVar[int]
    event_id: str
    type: str
    schema_version: int
    occurred_at: _timestamp_pb2.Timestamp
    producer: str
    correlation_id: str
    causation_id: str
    aggregate_type: str
    aggregate_id: str
    aggregate_version: int
    tenant_id: str
    job_submitted: JobSubmitted
    job_cancel_requested: JobCancelRequested
    job_result: JobResult
    identity_lifecycle: IdentityLifecycle
    live_changed: LiveChanged
    recording_completed: RecordingCompleted
    def __init__(self, event_id: _Optional[str] = ..., type: _Optional[str] = ..., schema_version: _Optional[int] = ..., occurred_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., producer: _Optional[str] = ..., correlation_id: _Optional[str] = ..., causation_id: _Optional[str] = ..., aggregate_type: _Optional[str] = ..., aggregate_id: _Optional[str] = ..., aggregate_version: _Optional[int] = ..., tenant_id: _Optional[str] = ..., job_submitted: _Optional[_Union[JobSubmitted, _Mapping]] = ..., job_cancel_requested: _Optional[_Union[JobCancelRequested, _Mapping]] = ..., job_result: _Optional[_Union[JobResult, _Mapping]] = ..., identity_lifecycle: _Optional[_Union[IdentityLifecycle, _Mapping]] = ..., live_changed: _Optional[_Union[LiveChanged, _Mapping]] = ..., recording_completed: _Optional[_Union[RecordingCompleted, _Mapping]] = ...) -> None: ...

class CapabilityQuery(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class JobQuery(_message.Message):
    __slots__ = ("attempt",)
    ATTEMPT_FIELD_NUMBER: _ClassVar[int]
    attempt: Attempt
    def __init__(self, attempt: _Optional[_Union[Attempt, _Mapping]] = ...) -> None: ...

class ObjectQuery(_message.Message):
    __slots__ = ("object",)
    OBJECT_FIELD_NUMBER: _ClassVar[int]
    object: ObjectRevision
    def __init__(self, object: _Optional[_Union[ObjectRevision, _Mapping]] = ...) -> None: ...

class LiveQuery(_message.Message):
    __slots__ = ("broadcast_id",)
    BROADCAST_ID_FIELD_NUMBER: _ClassVar[int]
    broadcast_id: str
    def __init__(self, broadcast_id: _Optional[str] = ...) -> None: ...

class ControlQuery(_message.Message):
    __slots__ = ("schema_version", "request_id", "tenant_id", "deadline", "capabilities", "job", "object", "live")
    SCHEMA_VERSION_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    TENANT_ID_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_FIELD_NUMBER: _ClassVar[int]
    CAPABILITIES_FIELD_NUMBER: _ClassVar[int]
    JOB_FIELD_NUMBER: _ClassVar[int]
    OBJECT_FIELD_NUMBER: _ClassVar[int]
    LIVE_FIELD_NUMBER: _ClassVar[int]
    schema_version: int
    request_id: str
    tenant_id: str
    deadline: _timestamp_pb2.Timestamp
    capabilities: CapabilityQuery
    job: JobQuery
    object: ObjectQuery
    live: LiveQuery
    def __init__(self, schema_version: _Optional[int] = ..., request_id: _Optional[str] = ..., tenant_id: _Optional[str] = ..., deadline: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., capabilities: _Optional[_Union[CapabilityQuery, _Mapping]] = ..., job: _Optional[_Union[JobQuery, _Mapping]] = ..., object: _Optional[_Union[ObjectQuery, _Mapping]] = ..., live: _Optional[_Union[LiveQuery, _Mapping]] = ...) -> None: ...

class Capabilities(_message.Message):
    __slots__ = ("supported",)
    SUPPORTED_FIELD_NUMBER: _ClassVar[int]
    supported: _containers.RepeatedCompositeFieldContainer[Capability]
    def __init__(self, supported: _Optional[_Iterable[_Union[Capability, _Mapping]]] = ...) -> None: ...

class JobSnapshot(_message.Message):
    __slots__ = ("attempt", "state")
    ATTEMPT_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    attempt: Attempt
    state: JobState
    def __init__(self, attempt: _Optional[_Union[Attempt, _Mapping]] = ..., state: _Optional[_Union[JobState, str]] = ...) -> None: ...

class LiveSnapshot(_message.Message):
    __slots__ = ("broadcast_id", "sequence", "state")
    BROADCAST_ID_FIELD_NUMBER: _ClassVar[int]
    SEQUENCE_FIELD_NUMBER: _ClassVar[int]
    STATE_FIELD_NUMBER: _ClassVar[int]
    broadcast_id: str
    sequence: int
    state: LiveState
    def __init__(self, broadcast_id: _Optional[str] = ..., sequence: _Optional[int] = ..., state: _Optional[_Union[LiveState, str]] = ...) -> None: ...

class ControlReply(_message.Message):
    __slots__ = ("schema_version", "request_id", "tenant_id", "capabilities", "job", "object", "live", "error")
    SCHEMA_VERSION_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    TENANT_ID_FIELD_NUMBER: _ClassVar[int]
    CAPABILITIES_FIELD_NUMBER: _ClassVar[int]
    JOB_FIELD_NUMBER: _ClassVar[int]
    OBJECT_FIELD_NUMBER: _ClassVar[int]
    LIVE_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    schema_version: int
    request_id: str
    tenant_id: str
    capabilities: Capabilities
    job: JobSnapshot
    object: Artifact
    live: LiveSnapshot
    error: Failure
    def __init__(self, schema_version: _Optional[int] = ..., request_id: _Optional[str] = ..., tenant_id: _Optional[str] = ..., capabilities: _Optional[_Union[Capabilities, _Mapping]] = ..., job: _Optional[_Union[JobSnapshot, _Mapping]] = ..., object: _Optional[_Union[Artifact, _Mapping]] = ..., live: _Optional[_Union[LiveSnapshot, _Mapping]] = ..., error: _Optional[_Union[Failure, str]] = ...) -> None: ...

class StorageIntent(_message.Message):
    __slots__ = ("object", "use", "max_bytes", "grant_until")
    OBJECT_FIELD_NUMBER: _ClassVar[int]
    USE_FIELD_NUMBER: _ClassVar[int]
    MAX_BYTES_FIELD_NUMBER: _ClassVar[int]
    GRANT_UNTIL_FIELD_NUMBER: _ClassVar[int]
    object: ObjectRevision
    use: TransferUse
    max_bytes: int
    grant_until: _timestamp_pb2.Timestamp
    def __init__(self, object: _Optional[_Union[ObjectRevision, _Mapping]] = ..., use: _Optional[_Union[TransferUse, str]] = ..., max_bytes: _Optional[int] = ..., grant_until: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class BroadcastIntent(_message.Message):
    __slots__ = ("broadcast_id", "version", "participant_id", "role", "scheduled_for", "grant_until")
    BROADCAST_ID_FIELD_NUMBER: _ClassVar[int]
    VERSION_FIELD_NUMBER: _ClassVar[int]
    PARTICIPANT_ID_FIELD_NUMBER: _ClassVar[int]
    ROLE_FIELD_NUMBER: _ClassVar[int]
    SCHEDULED_FOR_FIELD_NUMBER: _ClassVar[int]
    GRANT_UNTIL_FIELD_NUMBER: _ClassVar[int]
    broadcast_id: str
    version: int
    participant_id: str
    role: LiveRole
    scheduled_for: _timestamp_pb2.Timestamp
    grant_until: _timestamp_pb2.Timestamp
    def __init__(self, broadcast_id: _Optional[str] = ..., version: _Optional[int] = ..., participant_id: _Optional[str] = ..., role: _Optional[_Union[LiveRole, str]] = ..., scheduled_for: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., grant_until: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class ControlCommand(_message.Message):
    __slots__ = ("schema_version", "request_id", "tenant_id", "deadline", "capability", "storage", "broadcast")
    SCHEMA_VERSION_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    TENANT_ID_FIELD_NUMBER: _ClassVar[int]
    DEADLINE_FIELD_NUMBER: _ClassVar[int]
    CAPABILITY_FIELD_NUMBER: _ClassVar[int]
    STORAGE_FIELD_NUMBER: _ClassVar[int]
    BROADCAST_FIELD_NUMBER: _ClassVar[int]
    schema_version: int
    request_id: str
    tenant_id: str
    deadline: _timestamp_pb2.Timestamp
    capability: Capability
    storage: StorageIntent
    broadcast: BroadcastIntent
    def __init__(self, schema_version: _Optional[int] = ..., request_id: _Optional[str] = ..., tenant_id: _Optional[str] = ..., deadline: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ..., capability: _Optional[_Union[Capability, _Mapping]] = ..., storage: _Optional[_Union[StorageIntent, _Mapping]] = ..., broadcast: _Optional[_Union[BroadcastIntent, _Mapping]] = ...) -> None: ...

class Applied(_message.Message):
    __slots__ = ()
    def __init__(self) -> None: ...

class EphemeralGrant(_message.Message):
    __slots__ = ("value", "expires_at")
    VALUE_FIELD_NUMBER: _ClassVar[int]
    EXPIRES_AT_FIELD_NUMBER: _ClassVar[int]
    value: str
    expires_at: _timestamp_pb2.Timestamp
    def __init__(self, value: _Optional[str] = ..., expires_at: _Optional[_Union[datetime.datetime, _timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class CommandReply(_message.Message):
    __slots__ = ("schema_version", "request_id", "tenant_id", "applied", "grant", "error")
    SCHEMA_VERSION_FIELD_NUMBER: _ClassVar[int]
    REQUEST_ID_FIELD_NUMBER: _ClassVar[int]
    TENANT_ID_FIELD_NUMBER: _ClassVar[int]
    APPLIED_FIELD_NUMBER: _ClassVar[int]
    GRANT_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    schema_version: int
    request_id: str
    tenant_id: str
    applied: Applied
    grant: EphemeralGrant
    error: Failure
    def __init__(self, schema_version: _Optional[int] = ..., request_id: _Optional[str] = ..., tenant_id: _Optional[str] = ..., applied: _Optional[_Union[Applied, _Mapping]] = ..., grant: _Optional[_Union[EphemeralGrant, _Mapping]] = ..., error: _Optional[_Union[Failure, str]] = ...) -> None: ...
