"""Parse the documented OpenWebif EPG search response."""

from typing import Any, TypedDict

from .models import InvalidResponse


class Event(TypedDict):
    """Fields used to identify and display an EPG event."""

    id: int
    sref: str
    sname: str | None
    title: str
    shortdesc: str | None
    longdesc: str | None
    begin_timestamp: int
    end_timestamp: int


def parse_integer(value: object) -> int | None:
    """Parse receiver integer fields without interpreting booleans as numbers."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _optional_text(item: dict[str, Any], key: str) -> str | None:
    """Return an optional text field or reject a malformed value."""
    value = item.get(key)
    if value is not None and not isinstance(value, str):
        raise InvalidResponse(f"Invalid event {key}")
    return value


def parse_event(item: dict[str, Any]) -> Event:
    """Parse event identity and Unix times without using formatted dates."""
    event_id = parse_integer(item.get("id"))
    begin = parse_integer(item.get("begin_timestamp"))
    duration = parse_integer(item.get("duration_sec"))
    sref = item.get("sref")
    title = item.get("title")
    if (
        event_id is None
        or event_id < 0
        or begin is None
        or duration is None
        or duration <= 0
        or not isinstance(sref, str)
        or not sref.rstrip(":")
        or not isinstance(title, str)
        or not title
    ):
        raise InvalidResponse("Invalid EPG event identity or time")
    return Event(
        id=event_id,
        sref=sref,
        sname=_optional_text(item, "sname"),
        title=title,
        shortdesc=_optional_text(item, "shortdesc"),
        longdesc=_optional_text(item, "longdesc"),
        begin_timestamp=begin,
        end_timestamp=begin + duration,
    )
