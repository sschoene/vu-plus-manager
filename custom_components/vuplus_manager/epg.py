"""Parse the documented OpenWebif EPG search response."""

from collections import defaultdict
from typing import Any, Literal, TypedDict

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


class NamedReference(TypedDict):
    """A receiver-provided bouquet or service reference and label."""

    ref: str
    name: str


class ProgramRow(TypedDict):
    """Events and uncertainty for one receiver-provided service."""

    service: NamedReference
    current: Event | None
    next: Event | None
    current_status: Literal["available", "incomplete", "ambiguous"]
    next_status: Literal["candidate", "incomplete", "ambiguous"]
    events: list[Event]


def program_rows(services: list[NamedReference], events: list[Event], start: int) -> list[ProgramRow]:
    """Group bounded EPG observations without claiming complete receiver coverage."""
    unique: dict[tuple[str, int, int], Event] = {}
    for event in events:
        key = (event["sref"], event["id"], event["begin_timestamp"])
        if key in unique and unique[key] != event:
            raise InvalidResponse("Conflicting EPG event identity")
        unique[key] = event
    by_service: dict[str, list[Event]] = defaultdict(list)
    for event in unique.values():
        by_service[event["sref"]].append(event)

    rows: list[ProgramRow] = []
    for service in services:
        ordered = sorted(by_service[service["ref"]], key=lambda event: (event["begin_timestamp"], event["id"]))
        active = [event for event in ordered if event["begin_timestamp"] <= start < event["end_timestamp"]]
        if len(active) > 1:
            rows.append(ProgramRow(service=service, current=None, next=None, current_status="ambiguous", next_status="ambiguous", events=ordered))
            continue
        current = active[0] if active else None
        earliest = current["end_timestamp"] if current else start
        overlaps_current = current is not None and any(
            start < event["begin_timestamp"] < earliest for event in ordered
        )
        future = [event for event in ordered if event["begin_timestamp"] >= earliest]
        if overlaps_current or (
            len(future) > 1 and future[1]["begin_timestamp"] < future[0]["end_timestamp"]
        ):
            next_event = None
            next_status: Literal["candidate", "incomplete", "ambiguous"] = "ambiguous"
        elif future:
            next_event = future[0]
            next_status = "candidate"
        else:
            next_event = None
            next_status = "incomplete"
        rows.append(ProgramRow(
            service=service,
            current=current,
            next=next_event,
            current_status="available" if current else "incomplete",
            next_status=next_status,
            events=ordered,
        ))
    return rows


def parse_named_reference(ref: object, name: object) -> NamedReference:
    """Validate a receiver-provided reference and display label."""
    if (
        not isinstance(ref, str) or not ref.strip() or len(ref) > 512
        or not isinstance(name, str) or not name.strip() or len(name) > 512
    ):
        raise InvalidResponse("Invalid receiver reference or name")
    return NamedReference(ref=ref, name=name)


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
        or begin < 0
        or begin + duration > 8640000000000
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
