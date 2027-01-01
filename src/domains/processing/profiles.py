"""The v1 operation selects one output shape. Options never come from a client."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from domains.media.models import Kind, Role
from nutmegs.contracts.v1 import services_pb2 as w


@dataclass(frozen=True)
class Profile:
    source: Kind
    output: Kind
    role: Role
    artifact: w.ArtifactKind


PROFILES: Mapping[int, Profile] = MappingProxyType(
    {
        w.AUDIO_NORMALISE: Profile(Kind.AUDIO, Kind.AUDIO, Role.RENDITION, w.AUDIO),
        w.AUDIO_WAVEFORM: Profile(Kind.AUDIO, Kind.DOCUMENT, Role.WAVEFORM, w.DOCUMENT),
        w.AUDIO_EXTRACT: Profile(Kind.VIDEO, Kind.AUDIO, Role.RENDITION, w.AUDIO),
        w.VIDEO_ENCODE: Profile(Kind.VIDEO, Kind.VIDEO, Role.RENDITION, w.VIDEO),
        w.VIDEO_THUMBNAIL: Profile(Kind.VIDEO, Kind.IMAGE, Role.ARTWORK, w.IMAGE),
        w.IMAGE_RESIZE: Profile(Kind.IMAGE, Kind.IMAGE, Role.ARTWORK, w.IMAGE),
        w.IMAGE_OPTIMISE: Profile(Kind.IMAGE, Kind.IMAGE, Role.ARTWORK, w.IMAGE),
    }
)
