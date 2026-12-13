"""Recording metadata, validated identities and conservative action eligibility."""

from pathlib import PurePosixPath
from typing import Literal, NotRequired, TypedDict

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


def resolve_recording_bookmark(directory: object, bookmark: object) -> str:
    """Resolve a receiver bookmark against its current directory safely."""
    parent = recording_directory(directory)
    if not isinstance(bookmark, str) or not bookmark:
        raise InvalidResponse("Invalid recording bookmark")
    path = bookmark if bookmark.startswith("/") else f"{parent.rstrip('/')}/{bookmark}"
    resolved = recording_directory(path)
    if resolved == parent:
        raise InvalidResponse("Invalid recording bookmark")
    return resolved


class Recording(TypedDict):
    """Public recording metadata without receiver filesystem paths."""

    title: str | None
    description: str | None
    service: str | None
    recording_time: int | None
    length: str | None
    action_token: NotRequired[str]
    action: NotRequired[Literal["delete", "stop_delete"]]
    stop_token: NotRequired[str]
    playback_token: NotRequired[str]
    playback_active: NotRequired[bool]


class RecordingIdentity(TypedDict):
    """Stable receiver identity excluding file size and duration, which may grow."""

    reference: str
    filename: str
    recording_time: int
    title: str | None
    description: str | None
    service: str | None


class StopTimer(TypedDict):
    """Exact non-repeating running timer approved for stopping."""

    service: str
    begin: int
    end: int
    filename: str
    name: str


class RecordingAction(TypedDict):
    """Bind the recording, action and optional running timer in one token."""

    action: Literal["delete", "stop_delete", "stop"]
    recording: RecordingIdentity
    timer: StopTimer | None


def recording_identity(item: dict[str, object]) -> RecordingIdentity:
    """Require the observed TS movie-reference format and an identical media path."""
    filename, reference = item.get("filename"), item.get("serviceref")
    metadata = parse_recording(item)
    if (
        not isinstance(filename, str) or not filename.endswith(".ts")
        or recording_directory(filename) != filename or "%" in filename
        or not isinstance(reference, str)
        or reference != "1:0:0:0:0:0:0:0:0:0:" + filename
        or metadata["recording_time"] is None or metadata["recording_time"] <= 0
    ):
        raise InvalidResponse("Invalid recording identity")
    return RecordingIdentity(
        reference=reference, filename=filename, recording_time=metadata["recording_time"],
        title=metadata["title"], description=metadata["description"], service=metadata["service"],
    )


def recording_action(item: dict[str, object], timers: tuple[dict[str, object], ...]) -> RecordingAction | None:
    """Offer deletion only when fresh timer filenames establish a safe state."""
    try:
        identity = recording_identity(item)
    except InvalidResponse:
        return None
    associated: list[dict[str, object]] = []
    for timer in timers:
        state = parse_integer(timer.get("state"))
        filename = timer.get("filename")
        if state not in (0, 1, 2, 3):
            return None
        if state in (1, 2):
            try:
                if not isinstance(filename, str) or recording_directory(filename) != filename or "%" in filename:
                    return None
            except InvalidResponse:
                return None
        if isinstance(filename, str) and identity["filename"] in (filename, filename + ".ts") and state != 3:
            associated.append(timer)
    if not associated:
        return RecordingAction(action="delete", recording=identity, timer=None)
    if len(associated) != 1:
        return None
    timer = associated[0]
    begin, end = parse_integer(timer.get("begin")), parse_integer(timer.get("end"))
    service, name, filename = timer.get("serviceref"), timer.get("name"), timer.get("filename")
    if (
        parse_integer(timer.get("state")) != 2 or parse_integer(timer.get("repeated")) != 0
        or parse_integer(timer.get("justplay")) != 0 or parse_integer(timer.get("disabled")) != 0
        or begin is None or end is None or end <= begin
        or not isinstance(service, str) or len(service.split(":")) != 11
        or not service.startswith("1:") or not service.endswith(":")
        or not isinstance(name, str) or not isinstance(filename, str)
        or filename + ".ts" != identity["filename"]
        or sum(
            isinstance(other_service := other.get("serviceref"), str)
            and ":".join(other_service.split(":")[:11]).rstrip(":") == service.rstrip(":")
            and parse_integer(other.get("begin")) == begin and parse_integer(other.get("end")) == end
            for other in timers
        ) != 1
    ):
        return None
    return RecordingAction(action="stop_delete", recording=identity, timer=StopTimer(
        service=service, begin=begin, end=end, filename=filename, name=name,
    ))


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
    return filter_recording_metadata(
        [parse_recording(item) for item in items], query=query, service=service, sort=sort,
    )


def filter_recording_metadata(
    recordings: list[Recording], *, query: str, service: str | None, sort: RecordingSort,
) -> list[Recording]:
    """Filter decorated path-free metadata without discarding its action tokens."""
    query = query.casefold()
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
