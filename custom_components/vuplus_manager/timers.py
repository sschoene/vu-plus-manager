"""Match EPG events with timers without assuming an unknown state."""

from typing import Any, Literal

from .epg import Event, parse_integer

TimerStatus = Literal["active", "disabled", "none", "unknown"]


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
        matches = (has_id and eit == event["id"]) or (
            begin is not None
            and end is not None
            and end > begin
            and begin <= event["begin_timestamp"]
            and end >= event["end_timestamp"]
        )
        if not matches:
            if not has_id or not has_interval:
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
