"""A bounded plain-text profile for imported drafts and verified worker artifacts."""

import json
import re
from dataclasses import dataclass

from django.core.exceptions import ValidationError

from .models import Track

MAX_BYTES = 1024 * 1024
LANGUAGE = re.compile(r"[a-z]{2,3}(?:-[A-Z][a-z]{3})?(?:-(?:[A-Z]{2}|[0-9]{3}))?")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff\u2028-\u202e\u2066-\u2069]")


def language(value: str) -> None:
    if not isinstance(value, str) or not LANGUAGE.fullmatch(value):
        raise ValidationError("Invalid language tag.")


def integer(value: int, low: int, high: int) -> None:
    if type(value) is not int or not low <= value <= high:
        raise ValidationError("Invalid numeric value.")


def plain(value: str, maximum: int, *, optional: bool = False) -> str:
    if (
        not isinstance(value, str)
        or len(value) > maximum
        or (not optional and not value.strip())
        or CONTROL.search(value)
    ):
        raise ValidationError("Invalid plain text.")
    return value.strip()


def _unique(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError("Repeated field.")
        result[key] = value
    return result


def decode(body: bytes) -> dict:
    if not isinstance(body, bytes) or not 0 < len(body) <= MAX_BYTES:
        raise ValidationError("Invalid artifact size.")
    try:
        document = json.loads(body.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValidationError("Invalid artifact.") from None
    if not isinstance(document, dict):
        raise ValidationError("Invalid artifact.")
    return document


@dataclass(frozen=True)
class Document:
    segments: list[dict]
    chapters: list[dict]
    summary: str
    captions: bool


def _spans(rows: list, duration: int, *, chapters: bool = False) -> list[dict]:
    if not isinstance(rows, list) or len(rows) > (300 if chapters else 5000):
        raise ValidationError("Invalid span list.")
    output = []
    previous = 0
    required = {"start_ms", "end_ms", "title" if chapters else "text"}
    allowed = required | {"description" if chapters else "speaker"}
    for row in rows:
        if not isinstance(row, dict) or not required <= row.keys() <= allowed:
            raise ValidationError("Invalid span.")
        start, end = row["start_ms"], row["end_ms"]
        integer(start, previous, duration - 1)
        integer(end, start + 1, duration)
        previous = end
        if chapters:
            values = dict(
                title=plain(row["title"], 160),
                description=plain(row.get("description", ""), 1000, optional=True),
            )
        else:
            values = dict(
                text=plain(row["text"], 2000),
                speaker=plain(row.get("speaker", ""), 100, optional=True),
            )
        output.append({"start_ms": start, "end_ms": end, **values})
    return output


def validate(track: str, body: dict, duration: int) -> Document:
    integer(duration, 1, 14_400_000)
    if not isinstance(body, dict) or track not in Track.values:
        raise ValidationError("Invalid document.")
    if track == Track.SUMMARY:
        if set(body) != {"summary"}:
            raise ValidationError("Expected summary only.")
        return Document([], [], plain(body["summary"], 10000), False)
    if set(body) - {"segments", "chapters", "captions"} or not body.get("segments"):
        raise ValidationError("Missing or unexpected content.")
    captions = body.get("captions", False)
    if type(captions) is not bool:
        raise ValidationError("Invalid captions flag.")
    segments = _spans(body["segments"], duration)
    chapters = _spans(body.get("chapters", []), duration, chapters=True)
    if sum(len(s["text"].encode()) + len(s["speaker"].encode()) for s in segments) > MAX_BYTES:
        raise ValidationError("Too much timed text.")
    return Document(segments, chapters, "", captions)
