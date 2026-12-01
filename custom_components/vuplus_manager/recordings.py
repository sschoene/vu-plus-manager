"""Read-only recording metadata and receiver-supplied directory validation."""

from pathlib import PurePosixPath
from typing import Literal, TypedDict

from .epg import parse_integer
from .models import InvalidResponse

RecordingSort = Literal["date_asc", "date_desc", "title"]


def recording_directory(value: object) -> str:
    """Validate a receiver-supplied absolute directory without traversal."""
    if (
        not isinstance(value, str) or not value.startswith("/")
        or len(value) > 4096 or "\x00" in value or ".." in value.split("/")
    ):
        raise InvalidResponse("Invalid recording directory")
    return str(PurePosixPath(value))


class Recording(TypedDict):
    """Public recording metadata without receiver filesystem paths."""

    title: str | None
    description: str | None
    service: str | None
    recording_time: int | None
    length: str | None


def _text(item: dict[str, object], key: str) -> str | None:
    """Read an optional string field without masking malformed data."""
    value = item.get(key)
    if value is not None and not isinstance(value, str):
        raise InvalidResponse(f"Invalid recording {key}")
    return value


def parse_recording(item: dict[str, object]) -> Recording:
    """Extract documented display fields while keeping paths server-side."""
    raw_time = item.get("recordingtime")
    recording_time = parse_integer(raw_time)
    if raw_time is not None and recording_time is None:
        raise InvalidResponse("Invalid recording time")
    return Recording(
        title=_text(item, "eventname"),
        description=_text(item, "description"),
        service=_text(item, "servicename"),
        recording_time=recording_time,
        length=_text(item, "length"),
    )


def filter_recordings(
    items: tuple[dict[str, object], ...],
    *,
    query: str,
    service: str | None,
    sort: RecordingSort,
) -> list[Recording]:
    """Filter and sort recording metadata without exposing receiver paths."""
    query = query.casefold()
    recordings = [parse_recording(item) for item in items]
    recordings = [
        item
        for item in recordings
        if (service is None or item["service"] == service)
        and query in " ".join(
            (item["title"] or "", item["description"] or "", item["service"] or "")
        ).casefold()
    ]
    if sort == "title":
        recordings.sort(key=lambda item: (item["title"] or "").casefold())
    else:
        recordings.sort(
            key=lambda item: (
                item["recording_time"] is None,
                (item["recording_time"] or 0) * (1 if sort == "date_asc" else -1),
            )
        )
    return recordings
