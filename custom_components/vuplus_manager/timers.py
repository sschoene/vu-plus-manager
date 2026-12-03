"""Match EPG events with timers without assuming an unknown state."""

from datetime import datetime, timezone
import re
from typing import Any, Literal, NotRequired, TypedDict
from zoneinfo import ZoneInfo

from .epg import Event, parse_integer
from .models import InvalidResponse

TimerStatus = Literal["active", "disabled", "none", "unknown"]


class TimerIdentity(TypedDict):
    """Fields used to check a timer before a mutation."""

    sref: str
    begin: int
    end: int
    name: str
    disabled: int


class EditableTimerIdentity(TimerIdentity):
    """Fields required to preserve a timer during a verified rename."""

    description: str
    eit: int


class EpgTimerIdentity(TimerIdentity):
    """Include the event identity when deleting an EPG-associated timer."""

    eit: int


def _future_non_repeating_recording(item: dict[str, Any], now: int) -> TimerIdentity | None:
    """Identify a future recording with a known idle state and no recurrence."""
    sref, name = item.get("serviceref"), item.get("name")
    begin, end = parse_integer(item.get("begin")), parse_integer(item.get("end"))
    disabled, state = parse_integer(item.get("disabled")), parse_integer(item.get("state"))
    repeated = item.get("repeated")
    if (
        not isinstance(sref, str) or not sref.strip(": ") or len(sref) > 512
        or not isinstance(name, str) or not name.strip() or len(name) > 200
        or begin is None or end is None or begin <= now + 60 or end <= begin
        or disabled not in (0, 1) or state != (3 if disabled else 0)
        or not (repeated is False or parse_integer(repeated) == 0)
        or parse_integer(item.get("justplay")) != 0
        or item.get("cancelled") is not False
    ):
        return None
    return TimerIdentity(sref=sref, begin=begin, end=end, name=name, disabled=disabled)


def actionable_timer(item: dict[str, Any], now: int) -> TimerIdentity | None:
    """Identify a future manual recording timer with a known idle state."""
    if parse_integer(item.get("eit")) != 0:
        return None
    return _future_non_repeating_recording(item, now)


def created_manual_timer(item: dict[str, Any], now: int, repeated: int = 0) -> TimerIdentity | None:
    """Verify a newly created timer even when the receiver associates an EPG event."""
    event_id = parse_integer(item.get("eit"))
    if event_id is None or event_id < 0:
        return None
    if repeated:
        if parse_integer(item.get("repeated")) != repeated:
            return None
        item = {**item, "repeated": 0}
    return _future_non_repeating_recording(item, now)


def deletable_timer(item: dict[str, Any], now: int) -> TimerIdentity | EpgTimerIdentity | None:
    """Identify an idle, future timer with a verified manual or EPG event ID."""
    identity = _future_non_repeating_recording(item, now)
    event_id = parse_integer(item.get("eit"))
    if identity is None or event_id is None or event_id < 0:
        return None
    return identity if event_id == 0 else EpgTimerIdentity(**identity, eit=event_id)


def valid_timer_edit_name(name: str) -> bool:
    """Accept printable ASCII and German letters verified on the receiver."""
    return name.isprintable() and all(char.isascii() or char in "ÄÖÜäöüß" for char in name)


def editable_timer(item: dict[str, Any], now: int) -> EditableTimerIdentity | None:
    """Accept only the idle, default timer profile observed in edit probes."""
    identity = _future_non_repeating_recording(item, now)
    description = item.get("description")
    eit = parse_integer(item.get("eit"))
    if (
        identity is None
        or not valid_timer_edit_name(identity["name"])
        or not isinstance(description, str) or len(description) > 2000
        or not description.isascii() or (description and not description.isprintable())
        or eit is None or eit < 0
        or item.get("tags") != "" or item.get("dirname") != "None"
        or parse_integer(item.get("afterevent")) != 3
        or item.get("vpsplugin_enabled") is not False
        or item.get("vpsplugin_overwrite") is not False
        or parse_integer(item.get("vpsplugin_time")) != -1
        or parse_integer(item.get("autoadjust")) != 0
        or parse_integer(item.get("always_zap")) != -1
        or parse_integer(item.get("dontsave")) != 0
        or parse_integer(item.get("allow_duplicate")) != 1
        or item.get("asrefs") != "" or item.get("filename") is not None
        or "filename" not in item
    ):
        return None
    return EditableTimerIdentity(**identity, description=description, eit=eit)


def local_timer_timestamp(value: str, zone: ZoneInfo) -> int:
    """Convert an unambiguous HA-local minute to Unix seconds."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", value):
        raise ValueError("Invalid local time")
    local = datetime.strptime(value, "%Y-%m-%dT%H:%M")
    candidates = set()
    for fold in (0, 1):
        aware = local.replace(tzinfo=zone, fold=fold)
        if aware.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) == local:
            candidates.add(int(aware.timestamp()))
    if len(candidates) != 1:
        raise ValueError("Ambiguous or nonexistent local time")
    return candidates.pop()


class TimerView(TypedDict):
    """Public timer metadata without paths or receiver mutation identifiers."""

    title: str | None
    service: str | None
    begin: int | None
    end: int | None
    enabled: bool | None
    repeat: int | None
    action_token: NotRequired[str]
    delete_token: NotRequired[str]
    edit_token: NotRequired[str]


def parse_timer(item: dict[str, Any]) -> TimerView:
    """Validate timer display fields and the recurrence bitmask."""
    for field in ("name", "servicename"):
        if item.get(field) is not None and not isinstance(item[field], str):
            raise InvalidResponse(f"Invalid timer {field}")
    times: list[int | None] = []
    for field in ("begin", "end"):
        value = item.get(field)
        timestamp = parse_integer(value)
        if value is not None and (
            timestamp is None or timestamp < 0 or timestamp > 8640000000000
        ):
            raise InvalidResponse(f"Invalid timer {field}")
        times.append(timestamp)
    begin, end = times
    if begin is not None and end is not None and end <= begin:
        raise InvalidResponse("Invalid timer interval")
    disabled = parse_integer(item.get("disabled"))
    repeated = item.get("repeated")
    repeat_value = 0 if repeated is False else parse_integer(repeated)
    return TimerView(
        title=item.get("name"),
        service=item.get("servicename"),
        begin=begin,
        end=end,
        enabled=True if disabled == 0 else False if disabled == 1 else None,
        repeat=repeat_value if repeat_value is not None and 0 <= repeat_value <= 127 else None,
    )


def match_timer_status(event: Event, timers: tuple[dict[str, Any], ...]) -> TimerStatus:
    """Match by service and event ID or complete temporal coverage."""
    matching_disabled = False
    uncertain = False
    service = event["sref"].rstrip(":")
    for timer in timers:
        timer_service = timer.get("serviceref")
        if not isinstance(timer_service, str) or not timer_service.rstrip(":"):
            uncertain = True
            continue
        if timer_service.rstrip(":") != service:
            continue
        eit = parse_integer(timer.get("eit"))
        begin = parse_integer(timer.get("begin"))
        end = parse_integer(timer.get("end"))
        has_id = eit is not None and eit >= 0
        has_interval = begin is not None and end is not None and end > begin
        repeated = timer.get("repeated")
        non_repeating = repeated is False or parse_integer(repeated) == 0
        matches = (
            has_id and eit == event["id"]
            and (non_repeating or repeated is None or (
                begin is not None and end is not None and end > begin
                and begin < event["end_timestamp"] and end > event["begin_timestamp"]
            ))
        ) or (
            begin is not None
            and end is not None
            and end > begin
            and begin <= event["begin_timestamp"]
            and end >= event["end_timestamp"]
        )
        if not matches:
            if not has_id or not has_interval or not non_repeating:
                uncertain = True
            continue
        disabled = parse_integer(timer.get("disabled"))
        if disabled == 0:
            return "active"
        if disabled == 1:
            matching_disabled = True
        else:
            uncertain = True
    if uncertain:
        return "unknown"
    return "disabled" if matching_disabled else "none"
