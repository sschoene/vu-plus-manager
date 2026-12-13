"""Authenticated receiver status and guarded timer API."""

import asyncio
from collections import Counter
from copy import deepcopy
from datetime import datetime
import hashlib
import hmac
import json
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import (
    CAPABILITIES,
    CONF_ENABLE_EPG_TIMER_CREATE,
    CONF_ENABLE_TIMER_EDIT,
    CONF_ENABLE_TIMER_MANAGEMENT,
    CONF_ENABLE_TIMER_RESCHEDULE,
    CONF_INCLUDE_RADIO,
    CONF_ENABLE_RECEIVER_CONTROL,
    CONF_ENABLE_INSTANT_RECORDING,
    CONF_ENABLE_RECORDING_PLAYBACK,
    DOMAIN,
)
from .client import ApiError, OpenWebifError
from .coordinator import VuPlusCoordinator
from .tmdb import TmdbError
from .epg import Event, parse_event, parse_integer, parse_named_reference, program_rows
from .models import InvalidResponse
from .recordings import (
    filter_recording_metadata,
    parse_recording,
    recording_directory,
    resolve_recording_bookmark,
)
from .timers import actionable_timer, created_manual_timer, deletable_timer, editable_timer, local_timer_timestamp, match_timer_status, parse_timer, recording_in_progress, recording_scheduled, timer_edit_unavailable_reason, valid_timer_edit_name, verified_minute_shift
from .websocket_autotimer import websocket_autotimer_list, websocket_autotimer_manage
from .websocket_auth import can_control_receiver, require_receiver_control
from .websocket_recordings import (
    action_enabled, load_recordings, recording_views, websocket_recording_manage, websocket_recording_playback,
)
from .websocket_receiver import (
    websocket_receiver_power, websocket_receiver_record_now, websocket_receiver_status, websocket_receiver_zap,
)


_MAX_EDIT_LOG_APPEND = 256
_MAX_EPG_SERVICE_BOUQUETS = 32
_EPG_SERVICE_LOOKUP_CONCURRENCY = 4
_EPG_SERVICE_LOOKUP_TIMEOUT = 10


def _radio_enabled(coordinator: VuPlusCoordinator) -> bool:
    """Return whether this entry permits read-only radio browsing."""
    return coordinator.config_entry.options.get(CONF_INCLUDE_RADIO, True) is True


def _service_identity(reference: str) -> str:
    """Normalize only trailing separators used inconsistently by receiver responses."""
    return reference.rstrip(":")


async def _tv_service_references(coordinator: VuPlusCoordinator) -> set[str]:
    """Read bounded TV bouquet membership for safe EPG filtering and timer writes."""
    bouquets = await coordinator.client.async_get_bouquets("tv")
    if len(bouquets) > _MAX_EPG_SERVICE_BOUQUETS:
        raise InvalidResponse("Too many TV bouquets to verify service kind")
    semaphore = asyncio.Semaphore(_EPG_SERVICE_LOOKUP_CONCURRENCY)

    async def get_service_references(bouquet: str) -> set[str]:
        async with semaphore:
            raw_services = await coordinator.client.async_get_services(bouquet)
        services = [
            parse_named_reference(item.get("servicereference"), item.get("servicename"))
            for item in raw_services
        ]
        references = {_service_identity(service["ref"]) for service in services}
        if "" in references:
            raise InvalidResponse("Invalid TV service reference")
        return references

    service_lists = await asyncio.wait_for(
        asyncio.gather(*(get_service_references(item["ref"]) for item in bouquets)),
        timeout=_EPG_SERVICE_LOOKUP_TIMEOUT,
    )
    return set().union(*service_lists)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/timers/list",
        vol.Required("entry_id"): str,
        vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional("limit", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
    }
)
@callback
def websocket_timers_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return bounded, path-free timer metadata with snapshot freshness."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    try:
        timers = [parse_timer(item) for item in coordinator.data.timers]
    except InvalidResponse:
        connection.send_error(msg["id"], "timers_error", "The timer list is invalid.")
        return
    offset = msg["offset"]
    page = timers[offset : offset + msg["limit"]]
    can_manage = (
        coordinator.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT) is True
        and can_control_receiver(connection)
        and coordinator.last_update_success
    )
    can_edit = (
        coordinator.config_entry.options.get(CONF_ENABLE_TIMER_EDIT) is True
        and can_control_receiver(connection)
        and coordinator.last_update_success
    )
    if can_manage or can_edit:
        now = int(dt_util.utcnow().timestamp())
        raw_keys = [_raw_timer_key(item) for item in coordinator.data.timers]
        counts = Counter(raw_keys)
        try:
            zone = ZoneInfo(hass.config.time_zone)
        except ZoneInfoNotFoundError:
            zone = None
        for timer, item in zip(page, coordinator.data.timers[offset : offset + msg["limit"]], strict=True):
            if can_manage:
                identity = actionable_timer(item, now)
                if identity is None:
                    repeated = parse_integer(item.get("repeated"))
                    timer["toggle_unavailable_reason"] = "recurring" if repeated else "unsupported"
                else:
                    key = _timer_key(identity)
                    if (counts[key] != 1 or key in coordinator.uncertain_timer_operations
                            or key[0] in coordinator.uncertain_recurring_services):
                        timer["toggle_unavailable_reason"] = "uncertain"
                    else:
                        timer["action_token"] = _timer_action_token(
                            coordinator, {**identity, "snapshot": _timer_snapshot(item)}
                        )
            if can_manage and (delete_identity := deletable_timer(item, now)) is not None:
                key = _timer_key(delete_identity)
                if (counts[key] == 1 and key not in coordinator.uncertain_timer_operations
                        and key[0] not in coordinator.uncertain_recurring_services):
                    timer["delete_token"] = _timer_action_token(coordinator, delete_identity)
            if can_edit:
                edit_identity = editable_timer(item, now)
                if edit_identity is None:
                    timer["edit_unavailable_reason"] = timer_edit_unavailable_reason(item)
                else:
                    key = _timer_key(edit_identity)
                    if (counts[key] == 1 and key not in coordinator.uncertain_timer_operations
                            and key[0] not in coordinator.uncertain_recurring_services
                            and (not edit_identity.get("repeated") or (
                                not any(other[0] == key[0] for other in coordinator.uncertain_timer_operations)
                                and not any(service == key[0] for service, _ in coordinator.uncertain_timer_creations)
                            ))):
                        timer["edit_token"] = _timer_action_token(coordinator, edit_identity)
                        timer["reschedule_allowed"] = False
                        timer["reschedule_unavailable_reason"] = "one_minute_only"
                        timer["rename_ascii_only"] = "repeated" in edit_identity
                        if (zone is not None and verified_minute_shift(item, edit_identity, zone)
                                and all(other is not None and other[2] > other[1]
                                        and (other[0] != key[0] or other == key) for other in raw_keys)
                                and not any(other[0] == key[0] for other in coordinator.uncertain_timer_operations)
                                and not any(service == key[0] for service, _ in coordinator.uncertain_timer_creations)):
                            timer["shift_minute_allowed"] = True
                    else:
                        timer["edit_unavailable_reason"] = "uncertain"
    connection.send_result(msg["id"], {
        "timers": page,
        "total": len(timers),
        "offset": offset,
        "stale": not coordinator.last_update_success,
        "last_success": coordinator.last_success.isoformat() if coordinator.last_success else None,
        "management_available": can_manage,
        "edit_available": can_edit,
        "reschedule_available": can_edit and coordinator.config_entry.options.get(CONF_ENABLE_TIMER_RESCHEDULE) is True,
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/refresh",
    vol.Required("entry_id"): str,
})
@websocket_api.async_response
async def websocket_refresh(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Refresh the receiver coordinator before the card reloads its snapshots."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    await coordinator.async_refresh()
    connection.send_result(msg["id"], {
        "available": coordinator.last_update_success,
        "stale": not coordinator.last_update_success,
        "last_success": coordinator.last_success.isoformat() if coordinator.last_success else None,
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/epg/bouquets",
    vol.Required("entry_id"): str,
    vol.Required("kind"): vol.In(("tv", "radio")),
})
@websocket_api.async_response
async def websocket_epg_bouquets(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """List receiver bouquets for the chosen service kind."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    if msg["kind"] == "radio" and not _radio_enabled(coordinator):
        connection.send_error(msg["id"], "radio_disabled", "Radio browsing is disabled.")
        return
    try:
        bouquets = await coordinator.client.async_get_bouquets(msg["kind"])
    except OpenWebifError:
        connection.send_error(msg["id"], "bouquets_error", "Could not load receiver bouquets.")
        return
    if bouquets:
        coordinator.bouquets_supported = True
    connection.send_result(msg["id"], {"bouquets": bouquets})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/epg/services",
    vol.Required("entry_id"): str,
    vol.Required("bouquet"): vol.All(str, vol.Length(min=1, max=512)),
})
@websocket_api.async_response
async def websocket_epg_services(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """List validated TV services without requiring an EPG window."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    try:
        bouquets = await coordinator.client.async_get_bouquets("tv")
        if not any(item["ref"] == msg["bouquet"] for item in bouquets):
            connection.send_error(msg["id"], "invalid_bouquet", "The selected bouquet is not available.")
            return
        raw_services = await coordinator.client.async_get_services(msg["bouquet"])
        services = [parse_named_reference(item.get("servicereference"), item.get("servicename")) for item in raw_services]
        if len({item["ref"] for item in services}) != len(services):
            raise InvalidResponse("Duplicate service reference")
    except (OpenWebifError, InvalidResponse):
        connection.send_error(msg["id"], "services_error", "Could not load bouquet services.")
        return
    connection.send_result(msg["id"], {"services": services})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/epg/browse",
    vol.Required("entry_id"): str,
    vol.Required("kind"): vol.In(("tv", "radio")),
    vol.Required("bouquet"): vol.All(str, vol.Length(min=1, max=512)),
    vol.Required("day_offset"): vol.In(range(7)),
    vol.Optional("hour_offset", default=0): vol.In(range(0, 24, 2)),
})
@websocket_api.async_response
async def websocket_epg_browse(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Read a two-hour EPG window within the next seven days."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    if msg["kind"] == "radio" and not _radio_enabled(coordinator):
        connection.send_error(msg["id"], "radio_disabled", "Radio browsing is disabled.")
        return
    if type(msg["day_offset"]) is not int or type(msg["hour_offset"]) is not int:
        connection.send_error(msg["id"], "invalid_window", "Invalid EPG window.")
        return
    start = int(dt_util.utcnow().timestamp()) + msg["day_offset"] * 86400 + msg["hour_offset"] * 3600
    end = start + 7200
    try:
        bouquets = await coordinator.client.async_get_bouquets(msg["kind"])
        if not any(item["ref"] == msg["bouquet"] for item in bouquets):
            connection.send_error(msg["id"], "invalid_bouquet", "The selected bouquet is not available.")
            return
        raw_services = await coordinator.client.async_get_services(msg["bouquet"])
        services = [parse_named_reference(item.get("servicereference"), item.get("servicename")) for item in raw_services]
        refs = {item["ref"] for item in services}
        events = [parse_event(item) for item in await coordinator.client.async_get_bouquet_epg(msg["bouquet"], start)]
        if any(event["sref"] not in refs for event in events):
            raise InvalidResponse("EPG contains an unknown service")
    except (OpenWebifError, InvalidResponse):
        connection.send_error(msg["id"], "browse_error", "Could not load the bouquet EPG.")
        return
    stale = not coordinator.last_update_success
    now = int(dt_util.utcnow().timestamp())
    if events:
        coordinator.timed_epg_supported = True
    connection.send_result(msg["id"], {
        "services": services,
        "events": [
            {**event, "timer_status": "unknown" if stale else match_timer_status(event, coordinator.data.timers),
             "recording": None if stale else recording_in_progress(event, coordinator.data.timers, now),
             "scheduled_recording": None if stale else recording_scheduled(event, coordinator.data.timers, now)}
            for event in events
            if event["begin_timestamp"] < end and event["end_timestamp"] > start
        ],
        "start": start,
        "end": end,
        "timers_stale": stale,
        "timer_create_available": (
            msg["kind"] == "tv"
            and coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is True
            and can_control_receiver(connection)
        ),
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/epg/current",
    vol.Required("entry_id"): str,
    vol.Required("kind"): vol.In(("tv", "radio")),
    vol.Required("bouquet"): vol.All(str, vol.Length(min=1, max=512)),
    vol.Optional("day_offset"): vol.In(range(7)),
    vol.Optional("hour_offset"): vol.In(range(0, 24, 2)),
    vol.Optional("start_timestamp"): vol.Any("now", int),
})
@websocket_api.async_response
async def websocket_epg_current(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return bounded current-program observations for each selected service kind."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    if msg["kind"] == "radio" and not _radio_enabled(coordinator):
        connection.send_error(msg["id"], "radio_disabled", "Radio browsing is disabled.")
        return
    now = int(dt_util.utcnow().timestamp())
    absolute = "start_timestamp" in msg
    if absolute:
        if "day_offset" in msg or "hour_offset" in msg:
            connection.send_error(msg["id"], "invalid_window", "Invalid EPG window.")
            return
        requested = msg["start_timestamp"]
        if requested == "now":
            start = now
        elif type(requested) is int:
            try:
                zone = ZoneInfo(hass.config.time_zone)
                local_now = datetime.fromtimestamp(now, zone)
                local_start = datetime.fromtimestamp(requested, zone)
                day = (local_start.date() - local_now.date()).days
                if requested < now or not 0 <= day <= 6 or local_start.hour % 2 or local_start.minute or local_start.second:
                    raise ValueError("Invalid EPG window")
                start = requested
            except (ValueError, OverflowError, OSError, ZoneInfoNotFoundError):
                connection.send_error(msg["id"], "invalid_window", "Invalid EPG window.")
                return
        else:
            connection.send_error(msg["id"], "invalid_window", "Invalid EPG window.")
            return
    else:
        day_offset = msg.get("day_offset")
        hour_offset = msg.get("hour_offset", 0)
        if type(day_offset) is not int or type(hour_offset) is not int:
            connection.send_error(msg["id"], "invalid_window", "Invalid EPG window.")
            return
        start = now + day_offset * 86400 + hour_offset * 3600
    last_start = now + (6 * 24 + 22) * 3600
    try:
        bouquets = await coordinator.client.async_get_bouquets(msg["kind"])
        if not any(item["ref"] == msg["bouquet"] for item in bouquets):
            connection.send_error(msg["id"], "invalid_bouquet", "The selected bouquet is not available.")
            return
        raw_services = await coordinator.client.async_get_services(msg["bouquet"])
        services = [parse_named_reference(item.get("servicereference"), item.get("servicename")) for item in raw_services]
        refs = {item["ref"] for item in services}
        if len(refs) != len(services):
            raise InvalidResponse("Duplicate service reference")
        events: list[Event] = []
        end = start
        for index in range(3 if absolute else 4):
            window_start = start + index * 7200
            if not absolute and window_start > last_start:
                break
            end = window_start + 7200
            window = [parse_event(item) for item in await coordinator.client.async_get_bouquet_epg(msg["bouquet"], window_start)]
            if any(
                event["sref"] not in refs
                or event["begin_timestamp"] >= end
                or event["end_timestamp"] <= window_start
                for event in window
            ):
                raise InvalidResponse("EPG event outside service list or window")
            events.extend(window)
        rows = program_rows(services, events, start)
    except (OpenWebifError, InvalidResponse):
        connection.send_error(msg["id"], "browse_error", "Could not load the bouquet EPG.")
        return
    stale = not coordinator.last_update_success
    if events:
        coordinator.timed_epg_supported = True
    can_remove_timer = (
        not stale and msg["kind"] == "tv"
        and coordinator.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT) is True
        and can_control_receiver(connection)
    )
    counts = Counter(_raw_timer_key(timer) for timer in coordinator.data.timers)

    def with_timer_status(event: Event | None) -> dict[str, Any] | None:
        """Attach timer status without treating stale data as current."""
        if event is None:
            return None
        result = {**event, "timer_status": "unknown" if stale else match_timer_status(event, coordinator.data.timers),
                  "recording": None if stale else recording_in_progress(event, coordinator.data.timers, now),
                  "scheduled_recording": None if stale else recording_scheduled(event, coordinator.data.timers, now)}
        if can_remove_timer and (details := _epg_delete_details(event, coordinator, now, counts)) is not None:
            result.update(details)
        return result

    connection.send_result(msg["id"], {
        "programs": [
            {**row, "current": with_timer_status(row["current"]), "next": with_timer_status(row["next"]),
             "events": [with_timer_status(event) for event in row["events"]]}
            for row in rows
        ],
        "start": start,
        "end": end,
        "coverage": "bounded",
        "timers_stale": stale,
        "receiver_control_available": (
            msg["kind"] == "tv" and not stale
            and coordinator.config_entry.options.get(CONF_ENABLE_RECEIVER_CONTROL) is True
            and can_control_receiver(connection) and not coordinator.receiver_control_uncertain
        ),
        "instant_record_available": (
            msg["kind"] == "tv" and not stale
            and coordinator.config_entry.options.get(CONF_ENABLE_INSTANT_RECORDING) is True
            and can_control_receiver(connection) and not coordinator.recording_uncertain
            and not coordinator.receiver_control_uncertain
        ),
        "timer_create_available": (
            msg["kind"] == "tv"
            and coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is True
            and can_control_receiver(connection)
        ),
    })


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/status", vol.Required("entry_id"): str}
)
@callback
def websocket_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Return freshness and capability status without credentials or paths."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    available = set()
    if coordinator.epg_search_supported:
        available.add("epg_search")
    if coordinator.bouquets_supported:
        available.add("bouquets")
    if coordinator.timed_epg_supported:
        available.add("timed_epg")
    if coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is True:
        available.add("timer_create")
    if coordinator.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT) is True:
        available.update(("manual_timer_create", "timer_toggle", "timer_delete"))
    if coordinator.config_entry.options.get(CONF_ENABLE_TIMER_EDIT) is True:
        available.add("timer_edit")
    if coordinator.recording_folders_supported:
        available.add("recording_folders")
    if coordinator.autotimer_supported:
        available.add("autotimer")
    if action_enabled(coordinator, "delete") and not coordinator.recording_uncertain:
        available.add("recording_delete")
    if (action_enabled(coordinator, "stop") or action_enabled(coordinator, "stop_delete")) and not coordinator.recording_uncertain:
        available.add("recording_stop")
    connection.send_result(
        msg["id"],
        {
            "available": coordinator.last_update_success,
            "radio_enabled": _radio_enabled(coordinator),
            "tmdb_enabled": coordinator.tmdb() is not None,
            "last_success": coordinator.last_success.isoformat() if coordinator.last_success else None,
            "stale": not coordinator.last_update_success,
            "capabilities": {
                name: {
                    "available": name in available,
                    "reason": None if name in available else "Not enabled or not verified on this receiver.",
                }
                for name in CAPABILITIES
            },
        },
    )


def _timer_key(identity: dict[str, Any]) -> tuple[str, int, int]:
    return identity["sref"].rstrip(":"), identity["begin"], identity["end"]


def _timer_action_token(coordinator: VuPlusCoordinator, identity: dict[str, Any]) -> str:
    payload = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hmac.new(coordinator.timer_action_secret, payload, hashlib.sha256).hexdigest()


def _timer_snapshot(item: dict[str, Any]) -> str:
    """Fingerprint every receiver field so toggle actions cannot use stale state."""
    payload = json.dumps(item, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def _timer_toggle_preserves_fields(before: dict[str, Any], after: dict[str, Any], disabled: int) -> bool:
    """Allow only the expected status change and append-only receiver logs."""
    if "state" not in before or "disabled" not in before:
        return False
    expected = before.copy()
    expected["disabled"] = disabled
    expected["state"] = 3 if disabled else 0
    return _timer_preserves_fields(expected, after)


def _edit_token_matches(
    coordinator: VuPlusCoordinator, item: dict[str, Any], identity: dict[str, Any], now: int, token: str,
) -> bool:
    """Accept an unchanged snapshot or one with only appended receiver logs."""
    if hmac.compare_digest(_timer_action_token(coordinator, identity), token):
        return True
    logs = item.get("logentries")
    if not isinstance(logs, list):
        return False
    for count in range(len(logs) - 1, max(0, len(logs) - _MAX_EDIT_LOG_APPEND) - 1, -1):
        prefix = editable_timer({**item, "logentries": logs[:count]}, now)
        if prefix is not None and hmac.compare_digest(_timer_action_token(coordinator, prefix), token):
            return True
    return False


def _raw_timer_key(item: dict[str, Any]) -> tuple[str, int, int] | None:
    service = item.get("serviceref")
    begin, end = parse_integer(item.get("begin")), parse_integer(item.get("end"))
    if not isinstance(service, str) or not service.rstrip(":") or begin is None or end is None:
        return None
    return service.rstrip(":"), begin, end


def _epg_delete_details(
    event: Event, coordinator: VuPlusCoordinator, now: int, counts: Counter,
    timers: tuple[dict[str, Any], ...] | None = None,
) -> dict[str, Any] | None:
    """Expose the identity of one unambiguously associated deletable timer."""
    timers = coordinator.data.timers if timers is None else timers
    service = _service_identity(event["sref"])
    if event["begin_timestamp"] <= now or any(
        not isinstance(timer.get("serviceref"), str) or not timer["serviceref"].rstrip(":")
        for timer in timers
    ):
        return None
    matches = [
        timer for timer in timers
        if isinstance(timer.get("serviceref"), str)
        and _service_identity(timer["serviceref"]) == service
        and match_timer_status(event, (timer,)) != "none"
    ]
    if len(matches) != 1 or event["id"] == 0:
        return None
    timer = matches[0]
    identity = deletable_timer(timer, now)
    if (
        identity is None
        or identity["begin"] >= event["end_timestamp"]
        or identity["end"] <= event["begin_timestamp"]
    ):
        return None
    same_event = parse_integer(timer.get("eit")) == event["id"]
    if not same_event and (
        identity["begin"] > event["begin_timestamp"] or identity["end"] < event["end_timestamp"]
        or any(creation_service == service for creation_service, _ in coordinator.uncertain_timer_creations)
    ):
        return None
    key = _timer_key(identity)
    if (counts[key] != 1 or any(
            other[0] == key[0] and event["begin_timestamp"] < other[2]
            and event["end_timestamp"] > other[1]
            for other in coordinator.uncertain_timer_operations
        )
            or key[0] in coordinator.uncertain_recurring_services
            or (key[0], event["id"]) in coordinator.uncertain_timer_creations):
        return None
    return {
        "timer_delete_token": _timer_action_token(coordinator, identity),
        "timer_delete_details": {
            "name": identity["name"], "begin": identity["begin"], "end": identity["end"],
        },
    }


def _timer_preserves_fields(
    before: dict[str, Any],
    after: dict[str, Any],
    *,
    name: str | None = None,
    times: tuple[int, int] | None = None,
) -> bool:
    """Compare preserved fields and account for expected edit-related changes."""
    if before.keys() != after.keys():
        return False
    expected = before.copy()
    if name is not None:
        expected["name"] = name
    if times is not None:
        expected["begin"], expected["end"] = after["begin"], after["end"]
        if "duration" in before:
            expected["duration"] = times[1] - times[0]
        for field in ("realbegin", "realend", "startprepare", "nextactivation"):
            if field not in before:
                continue
            old, new = before[field], after[field]
            if field == "nextactivation" and old is None:
                if new is not None and type(new) is not int:
                    return False
            elif type(new) is not type(old):
                return False
            expected[field] = new
    if "logentries" in before and "logentries" in after:
        old_logs, new_logs = before["logentries"], after["logentries"]
        if not isinstance(old_logs, list) or not isinstance(new_logs, list):
            return False
        if json.dumps(old_logs, sort_keys=True) != json.dumps(new_logs[:len(old_logs)], sort_keys=True):
            return False
        expected["logentries"] = new_logs
    return json.dumps(expected, sort_keys=True) == json.dumps(after, sort_keys=True)


def _minute_shift_preserves_derived(
    before: dict[str, Any], after: dict[str, Any], begin: int, end: int, zone: ZoneInfo,
) -> bool:
    """Verify the timing metadata observed in the isolated one-minute probes."""
    old_next = before["nextactivation"]
    new_next = after["nextactivation"]
    return (
        after["realbegin"] == datetime.fromtimestamp(begin, zone).strftime("%d.%m.%Y %H:%M")
        and after["realend"] == datetime.fromtimestamp(end, zone).strftime("%d.%m.%Y %H:%M")
        and type(after["startprepare"]) is int
        and after["startprepare"] == before["startprepare"] + 60
        and (new_next is None if old_next is None else (
            type(new_next) is int and new_next in (old_next, old_next + 60)
        ))
    )


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/timer/rename",
    vol.Required("entry_id"): str,
    vol.Required("token"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
    vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    vol.Required("confirm"): vol.All(bool, vol.In((True,))),
})
@require_receiver_control
@websocket_api.async_response
async def websocket_timer_rename(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Rename only a freshly verified idle timer with an observed profile."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    if not valid_timer_edit_name(msg["name"]):
        connection.send_error(msg["id"], "invalid_name", "Use printable ASCII characters or ÄÖÜäöüß for the timer name.")
        return
    async with coordinator.timer_create_lock:
        if coordinator.config_entry.options.get(CONF_ENABLE_TIMER_EDIT) is not True:
            connection.send_error(msg["id"], "timer_unavailable", "Timer editing is not enabled.")
            return
        if not coordinator.last_update_success:
            connection.send_error(msg["id"], "timer_stale", "Receiver data is stale.")
            return
        try:
            before = await coordinator.client.async_get_timers()
        except OpenWebifError:
            connection.send_error(msg["id"], "timer_check_failed", "Could not read the current timer list.")
            return
        now = int(dt_util.utcnow().timestamp())
        identities = [identity for item in before if (identity := editable_timer(item, now)) is not None
                      and _edit_token_matches(coordinator, item, identity, now, msg["token"])]
        if len(identities) != 1:
            connection.send_error(msg["id"], "timer_changed", "The timer changed or is not eligible.")
            return
        identity = identities[0]
        key = _timer_key(identity)
        if sum(_raw_timer_key(item) == key for item in before) != 1:
            connection.send_error(msg["id"], "timer_changed", "The timer identity is ambiguous.")
            return
        original = deepcopy(next(item for item in before if _raw_timer_key(item) == key))
        recurring = identity.get("repeated", 0) != 0
        if (key in coordinator.uncertain_timer_operations
                or key[0] in coordinator.uncertain_recurring_services
                or (recurring and (
                    any(other[0] == key[0] for other in coordinator.uncertain_timer_operations)
                    or any(service == key[0] for service, _ in coordinator.uncertain_timer_creations)
                ))):
            connection.send_error(msg["id"], "timer_uncertain", "Check the receiver before retrying.")
            return
        if "repeated" in identity and not msg["name"].isascii():
            connection.send_error(msg["id"], "invalid_name", "Use printable ASCII characters for this timer profile.")
            return
        if identity["name"] == msg["name"]:
            connection.send_error(msg["id"], "invalid_name", "Choose a different timer name.")
            return
        if coordinator.config_entry.options.get(CONF_ENABLE_TIMER_EDIT) is not True:
            connection.send_error(msg["id"], "timer_unavailable", "Timer editing is not enabled.")
            return
        coordinator.uncertain_timer_operations.add(key)
        if recurring:
            coordinator.uncertain_recurring_services.add(key[0])
        error: OpenWebifError | None = None
        try:
            await coordinator.client.async_rename_timer(identity, msg["name"])
        except OpenWebifError as err:
            error = err
        await coordinator.async_refresh()
        after = [item for item in coordinator.data.timers if _raw_timer_key(item) == key] if coordinator.last_update_success else None
        expected = {**identity, "name": msg["name"]}
        expected.pop("snapshot", None)
        actual = editable_timer(after[0], int(dt_util.utcnow().timestamp())) if after and len(after) == 1 else None
        if actual is not None:
            actual.pop("snapshot", None)
        if (error is not None or after is None or len(after) != 1
                or actual != expected
                or not _timer_preserves_fields(original, after[0], name=msg["name"])):
            connection.send_error(msg["id"], "timer_uncertain", "The timer may have changed. Check the receiver before retrying.")
            return
        coordinator.uncertain_timer_operations.discard(key)
        if recurring:
            coordinator.uncertain_recurring_services.discard(key[0])
        connection.send_result(msg["id"], {"outcome": "renamed"})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/timer/reschedule",
    vol.Required("entry_id"): str,
    vol.Required("token"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
    vol.Required("begin"): vol.All(str, vol.Length(min=16, max=16)),
    vol.Required("end"): vol.All(str, vol.Length(min=16, max=16)),
    vol.Required("confirm"): vol.All(bool, vol.In((True,))),
})
@require_receiver_control
@websocket_api.async_response
async def websocket_timer_reschedule(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Move a verified idle timer while preserving its other properties."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    timezone_name = hass.config.time_zone
    try:
        zone = ZoneInfo(timezone_name)
        begin = local_timer_timestamp(msg["begin"], zone)
        end = local_timer_timestamp(msg["end"], zone)
    except (ValueError, ZoneInfoNotFoundError, OverflowError):
        connection.send_error(msg["id"], "invalid_time", "Use valid, unambiguous local times.")
        return
    if begin <= int(dt_util.utcnow().timestamp()) + 60 or end <= begin:
        connection.send_error(msg["id"], "invalid_time", "Choose a future start and a later end.")
        return
    async with coordinator.timer_create_lock:
        if (coordinator.config_entry.options.get(CONF_ENABLE_TIMER_EDIT) is not True
                or coordinator.config_entry.options.get(CONF_ENABLE_TIMER_RESCHEDULE) is not True):
            connection.send_error(msg["id"], "timer_unavailable", "Timer editing is not enabled.")
            return
        if not coordinator.last_update_success:
            connection.send_error(msg["id"], "timer_stale", "Receiver data is stale.")
            return
        try:
            before = await coordinator.client.async_get_timers()
        except OpenWebifError:
            connection.send_error(msg["id"], "timer_check_failed", "Could not read the current timer list.")
            return
        now = int(dt_util.utcnow().timestamp())
        identities = [identity for item in before if (identity := editable_timer(item, now)) is not None
                      and _edit_token_matches(coordinator, item, identity, now, msg["token"])]
        if (len(identities) != 1
                or identities[0]["begin"] % 60 != 0 or identities[0]["end"] % 60 != 0):
            connection.send_error(msg["id"], "timer_changed", "The timer changed or is not eligible.")
            return
        identity = identities[0]
        extended = "repeated" in identity
        recurring = bool(identity.get("repeated", 0))
        old_key = _timer_key(identity)
        new_key = (old_key[0], begin, end)
        if old_key == new_key:
            connection.send_error(msg["id"], "invalid_time", "Choose a different timer interval.")
            return
        if sum(_raw_timer_key(item) == old_key for item in before) != 1:
            connection.send_error(msg["id"], "timer_changed", "The timer identity is ambiguous.")
            return
        original = deepcopy(next(item for item in before if _raw_timer_key(item) == old_key))
        if (
            begin != identity["begin"] + 60 or end != identity["end"] + 60
            or not verified_minute_shift(original, identity, zone)
        ):
            connection.send_error(msg["id"], "timer_unavailable", "Only the verified one-minute forward shift is available.")
            return
        if ("duration" in original
                and (type(original["duration"]) is not int
                     or original["duration"] != identity["end"] - identity["begin"])):
            connection.send_error(msg["id"], "timer_check_failed", "The timer duration could not be verified.")
            return
        if new_key[0] in coordinator.uncertain_recurring_services or any(other[0] == new_key[0] and (extended or (begin < other[2] and end > other[1]))
               for other in coordinator.uncertain_timer_operations) or any(
                   service == new_key[0] for service, _ in coordinator.uncertain_timer_creations
               ) or old_key in coordinator.uncertain_timer_operations:
            connection.send_error(msg["id"], "timer_uncertain", "Check the receiver before retrying.")
            return
        for item in before:
            other_key = _raw_timer_key(item)
            if other_key is None or other_key[2] <= other_key[1]:
                connection.send_error(msg["id"], "timer_check_failed", "The timer list contains an unknown identity.")
                return
            if other_key == old_key or other_key[0] != new_key[0]:
                continue
            if extended:
                connection.send_error(msg["id"], "timer_exists", "Another timer exists for this service.")
                return
            repeated = item.get("repeated")
            if not (repeated is False or parse_integer(repeated) == 0):
                connection.send_error(msg["id"], "timer_unknown", "A repeating timer exists for this service.")
                return
            if begin < other_key[2] and end > other_key[1]:
                connection.send_error(msg["id"], "timer_exists", "A timer overlaps this service and interval.")
                return
        if (coordinator.config_entry.options.get(CONF_ENABLE_TIMER_EDIT) is not True
                or coordinator.config_entry.options.get(CONF_ENABLE_TIMER_RESCHEDULE) is not True):
            connection.send_error(msg["id"], "timer_unavailable", "Timer editing is not enabled.")
            return
        if timezone_name != hass.config.time_zone or begin <= int(dt_util.utcnow().timestamp()) + 60:
            connection.send_error(msg["id"], "invalid_time", "Choose a future start and a later end.")
            return
        coordinator.uncertain_timer_operations.update((old_key, new_key))
        if recurring:
            coordinator.uncertain_recurring_services.add(old_key[0])
        error: OpenWebifError | None = None
        try:
            await coordinator.client.async_reschedule_timer(identity, begin, end)
        except OpenWebifError as err:
            error = err
        await coordinator.async_refresh()
        timers = coordinator.data.timers if coordinator.last_update_success else None
        old_matches = [item for item in timers if _raw_timer_key(item) == old_key] if timers is not None else None
        new_matches = [item for item in timers if _raw_timer_key(item) == new_key] if timers is not None else None
        expected = {**identity, "begin": begin, "end": end}
        expected.pop("snapshot", None)
        actual = editable_timer(new_matches[0], int(dt_util.utcnow().timestamp())) if new_matches and len(new_matches) == 1 else None
        if actual is not None:
            actual.pop("snapshot", None)
        if (error is not None or old_matches is None or old_matches or new_matches is None
                or len(new_matches) != 1
                or actual != expected
                or not _minute_shift_preserves_derived(original, new_matches[0], begin, end, zone)
                or not _timer_preserves_fields(original, new_matches[0], times=(begin, end))):
            connection.send_error(msg["id"], "timer_uncertain", "The timer may have changed. Check the receiver before retrying.")
            return
        coordinator.uncertain_timer_operations.difference_update((old_key, new_key))
        if recurring:
            coordinator.uncertain_recurring_services.discard(old_key[0])
        connection.send_result(msg["id"], {"outcome": "rescheduled"})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/timer/manage",
    vol.Required("entry_id"): str,
    vol.Required("action"): vol.In(("toggle", "delete")),
    vol.Required("token"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
    vol.Required("confirm"): vol.All(bool, vol.In((True,))),
    vol.Optional("epg_event"): {
        vol.Required("sref"): vol.All(str, vol.Length(min=1, max=512)),
        vol.Required("id"): vol.All(int, vol.Range(min=1)),
        vol.Required("begin_timestamp"): int,
        vol.Required("end_timestamp"): int,
    },
})
@require_receiver_control
@websocket_api.async_response
async def websocket_timer_manage(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Mutate only a uniquely matched future, non-repeating recording timer."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    async with coordinator.timer_create_lock:
        if coordinator.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT) is not True:
            connection.send_error(msg["id"], "timer_unavailable", "Timer management is not enabled.")
            return
        if not coordinator.last_update_success:
            connection.send_error(msg["id"], "timer_stale", "Receiver data is stale.")
            return
        try:
            before = await coordinator.client.async_get_timers()
        except OpenWebifError:
            connection.send_error(msg["id"], "timer_check_failed", "Could not read the current timer list.")
            return
        now = int(dt_util.utcnow().timestamp())
        if "epg_event" in msg:
            epg = msg["epg_event"]
            if (msg["action"] != "delete" or not epg["sref"].rstrip(":")
                    or any(type(epg[field]) is not int for field in ("id", "begin_timestamp", "end_timestamp"))
                    or epg["end_timestamp"] <= epg["begin_timestamp"]):
                connection.send_error(msg["id"], "invalid_format", "Invalid EPG timer association.")
                return
            event: Event = {
                **epg, "sname": None, "title": "", "shortdesc": None, "longdesc": None,
            }
            details = _epg_delete_details(
                event, coordinator, now, Counter(_raw_timer_key(timer) for timer in before), tuple(before),
            )
            if details is None or not hmac.compare_digest(details["timer_delete_token"], msg["token"]):
                connection.send_error(msg["id"], "timer_changed", "The EPG timer association changed or is ambiguous.")
                return
        identify = deletable_timer if msg["action"] == "delete" else actionable_timer
        matches = []
        for item in before:
            identity = identify(item, now)
            if identity is None:
                continue
            token_identity = (
                {**identity, "snapshot": _timer_snapshot(item)}
                if msg["action"] == "toggle" else identity
            )
            if hmac.compare_digest(_timer_action_token(coordinator, token_identity), msg["token"]):
                matches.append((item, identity))
        if len(matches) != 1:
            connection.send_error(msg["id"], "timer_changed", "The timer changed or is not eligible.")
            return
        before_item, identity = matches[0]
        key = _timer_key(identity)
        if sum(_raw_timer_key(item) == key for item in before) != 1:
            connection.send_error(msg["id"], "timer_changed", "The timer identity is ambiguous.")
            return
        if key in coordinator.uncertain_timer_operations or key[0] in coordinator.uncertain_recurring_services:
            connection.send_error(msg["id"], "timer_uncertain", "Check the receiver before retrying.")
            return
        if coordinator.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT) is not True:
            connection.send_error(msg["id"], "timer_unavailable", "Timer management is not enabled.")
            return
        coordinator.uncertain_timer_operations.add(key)
        error: OpenWebifError | None = None
        try:
            await coordinator.client.async_change_timer_state(msg["action"], identity["sref"], identity["begin"], identity["end"])
        except OpenWebifError as err:
            error = err
        await coordinator.async_refresh()
        after = [item for item in coordinator.data.timers if _raw_timer_key(item) == key] if coordinator.last_update_success else None
        rejected_unchanged = (
            after is not None and len(after) == 1
            and identify(after[0], int(dt_util.utcnow().timestamp())) == identity
            and (
                msg["action"] == "delete"
                or _timer_toggle_preserves_fields(before_item, after[0], identity["disabled"])
            )
        )
        if isinstance(error, ApiError) and rejected_unchanged:
            coordinator.uncertain_timer_operations.discard(key)
            connection.send_error(msg["id"], "timer_rejected", str(error))
            return
        expected = {**identity, "disabled": 1 - identity["disabled"]}
        if msg["action"] == "delete":
            verified = after is not None and not after
        else:
            verified = (
                after is not None and len(after) == 1
                and actionable_timer(after[0], int(dt_util.utcnow().timestamp())) == expected
                and _timer_toggle_preserves_fields(before_item, after[0], expected["disabled"])
            )
        if error is not None or not verified:
            connection.send_error(msg["id"], "timer_uncertain", "Check the receiver before retrying.")
            return
        coordinator.uncertain_timer_operations.discard(key)
        connection.send_result(msg["id"], {"outcome": "deleted" if msg["action"] == "delete" else "toggled"})


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/timer/manual_create",
    vol.Required("entry_id"): str,
    vol.Required("bouquet"): vol.All(str, vol.Length(min=1, max=512)),
    vol.Required("sref"): vol.All(str, vol.Length(min=1, max=512)),
    vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    vol.Required("begin"): vol.All(str, vol.Length(min=16, max=16)),
    vol.Required("end"): vol.All(str, vol.Length(min=16, max=16)),
    vol.Optional("repeated", default=0): vol.All(int, vol.Range(min=0, max=127)),
    vol.Required("confirm"): vol.All(bool, vol.In((True,))),
})
@require_receiver_control
@websocket_api.async_response
async def websocket_manual_timer_create(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Create a disabled timer for a verified TV service and local interval."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    timezone_name = hass.config.time_zone
    try:
        zone = ZoneInfo(timezone_name)
        begin = local_timer_timestamp(msg["begin"], zone)
        end = local_timer_timestamp(msg["end"], zone)
    except (ValueError, ZoneInfoNotFoundError, OverflowError):
        connection.send_error(msg["id"], "invalid_time", "Use valid, unambiguous local times.")
        return
    if begin <= int(dt_util.utcnow().timestamp()) + 60 or end <= begin:
        connection.send_error(msg["id"], "invalid_time", "Choose a future start and a later end.")
        return
    repeated = msg["repeated"]
    if type(repeated) is not int:
        connection.send_error(msg["id"], "invalid_repeat", "Choose valid weekdays.")
        return
    if repeated and not repeated & (1 << dt_util.utc_from_timestamp(begin).astimezone(zone).weekday()):
        connection.send_error(msg["id"], "invalid_repeat", "The start date must be a selected weekday.")
        return
    identity = {"sref": msg["sref"], "begin": begin, "end": end}
    key = _timer_key(identity)
    async with coordinator.timer_create_lock:
        if coordinator.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT) is not True:
            connection.send_error(msg["id"], "timer_unavailable", "Timer management is not enabled.")
            return
        if key[0] in coordinator.uncertain_recurring_services or any(
            other[0] == key[0] and (repeated or begin < other[2] and end > other[1])
            for other in coordinator.uncertain_timer_operations
        ) or any(service == key[0] for service, _ in coordinator.uncertain_timer_creations):
            connection.send_error(msg["id"], "timer_uncertain", "Check the receiver before retrying.")
            return
        if not coordinator.last_update_success:
            connection.send_error(msg["id"], "timer_stale", "Receiver data is stale.")
            return
        try:
            bouquets = await coordinator.client.async_get_bouquets("tv")
            if not any(item["ref"] == msg["bouquet"] for item in bouquets):
                connection.send_error(msg["id"], "invalid_service", "The bouquet is no longer available.")
                return
            services = await coordinator.client.async_get_services(msg["bouquet"])
            parsed = [parse_named_reference(item.get("servicereference"), item.get("servicename")) for item in services]
            if sum(item["ref"] == msg["sref"] for item in parsed) != 1:
                connection.send_error(msg["id"], "invalid_service", "The service is no longer uniquely available.")
                return
            timers = await coordinator.client.async_get_timers()
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "timer_check_failed", "Could not verify services and timers.")
            return
        for item in timers:
            other_key = _raw_timer_key(item)
            if other_key is None or other_key[2] <= other_key[1]:
                connection.send_error(msg["id"], "timer_check_failed", "The timer list contains an unknown identity.")
                return
            if other_key[0] != key[0]:
                continue
            if repeated:
                connection.send_error(msg["id"], "timer_unknown", "A timer already exists for this service.")
                return
            existing_repeated = item.get("repeated")
            if not (existing_repeated is False or parse_integer(existing_repeated) == 0):
                connection.send_error(msg["id"], "timer_unknown", "A repeating timer exists for this service.")
                return
            if begin < other_key[2] and end > other_key[1]:
                connection.send_error(msg["id"], "timer_exists", "A timer overlaps this service and interval.")
                return
        if coordinator.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT) is not True:
            connection.send_error(msg["id"], "timer_unavailable", "Timer management is not enabled.")
            return
        if timezone_name != hass.config.time_zone or begin <= int(dt_util.utcnow().timestamp()) + 60:
            connection.send_error(msg["id"], "invalid_time", "Choose a future start and a later end.")
            return
        coordinator.uncertain_timer_operations.add(key)
        if repeated:
            coordinator.uncertain_recurring_services.add(key[0])
        error: OpenWebifError | None = None
        try:
            if repeated:
                await coordinator.client.async_create_manual_timer(msg["sref"], begin, end, msg["name"], repeated)
            else:
                await coordinator.client.async_create_manual_timer(msg["sref"], begin, end, msg["name"])
        except OpenWebifError as err:
            error = err
        await coordinator.async_refresh()
        matches = [item for item in coordinator.data.timers if _raw_timer_key(item) == key] if coordinator.last_update_success else None
        if not repeated and isinstance(error, ApiError) and matches == []:
            coordinator.uncertain_timer_operations.discard(key)
            connection.send_error(msg["id"], "timer_rejected", str(error))
            return
        expected = {**identity, "name": msg["name"], "disabled": 1}
        if error is not None or matches is None or len(matches) != 1 or created_manual_timer(matches[0], int(dt_util.utcnow().timestamp()), repeated) != expected:
            connection.send_error(msg["id"], "timer_uncertain", "Check the receiver before retrying.")
            return
        coordinator.uncertain_timer_operations.discard(key)
        coordinator.uncertain_recurring_services.discard(key[0])
        connection.send_result(msg["id"], {"outcome": "created_disabled"})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/epg/search",
        vol.Required("entry_id"): str,
        vol.Required("query"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    }
)
@websocket_api.async_response
async def websocket_epg_search(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Search the EPG and report timer state using the current snapshot."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    try:
        events = [parse_event(item) for item in await coordinator.client.async_search_epg(msg["query"])]
    except (OpenWebifError, InvalidResponse):
        connection.send_error(msg["id"], "epg_error", "The EPG search failed.")
        return
    radio_enabled = _radio_enabled(coordinator)
    timer_creation_configured = (
        coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is True
        and can_control_receiver(connection)
    )
    timer_management_configured = (
        coordinator.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT) is True
        and can_control_receiver(connection)
    )
    tv_service_references: set[str] | None = None
    service_kind_verification_failed = False
    if not radio_enabled or timer_creation_configured or timer_management_configured:
        try:
            tv_service_references = await _tv_service_references(coordinator)
        except (OpenWebifError, InvalidResponse, asyncio.TimeoutError):
            if not radio_enabled:
                connection.send_error(
                    msg["id"],
                    "epg_filter_failed",
                    "Could not verify TV services while Radio is disabled.",
                )
                return
            service_kind_verification_failed = timer_creation_configured
    if not radio_enabled:
        events = [
            event for event in events
            if tv_service_references is not None
            and _service_identity(event["sref"]) in tv_service_references
        ]
    coordinator.epg_search_supported = True
    stale = not coordinator.last_update_success
    timer_create_available = timer_creation_configured and tv_service_references is not None
    now = int(dt_util.utcnow().timestamp())
    counts = Counter(_raw_timer_key(timer) for timer in coordinator.data.timers)

    def event_result(event: Event) -> dict[str, Any]:
        result = {
            **event,
            "timer_status": "unknown" if stale else match_timer_status(event, coordinator.data.timers),
            "timer_create_available": (
                timer_create_available and tv_service_references is not None
                and _service_identity(event["sref"]) in tv_service_references
            ),
        }
        if (not stale and timer_management_configured and tv_service_references is not None
                and _service_identity(event["sref"]) in tv_service_references):
            details = _epg_delete_details(event, coordinator, now, counts)
            if details is not None:
                result.update(details)
        return result

    connection.send_result(
        msg["id"],
        {
            "events": [event_result(event) for event in events],
            "timers_stale": stale,
            "timer_create_available": timer_create_available,
            "service_kind_verification_failed": service_kind_verification_failed,
            "tmdb_enabled": coordinator.tmdb() is not None,
            "timers_last_success": (
                coordinator.last_success.isoformat() if coordinator.last_success else None
            ),
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/timer/create",
        vol.Required("entry_id"): str,
        vol.Required("query"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
        vol.Required("sref"): vol.All(str, vol.Length(min=1, max=512)),
        vol.Required("event_id"): vol.All(int, vol.Range(min=0)),
        vol.Required("begin_timestamp"): int,
        vol.Required("end_timestamp"): int,
        vol.Required("confirm"): vol.All(bool, vol.In((True,))),
    }
)
@require_receiver_control
@websocket_api.async_response
async def websocket_timer_create(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Validate an EPG event, prevent duplicates and verify the receiver write."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    async with coordinator.timer_create_lock:
        if coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is not True:
            connection.send_error(msg["id"], "timer_unavailable", "Timer creation is not enabled for this receiver.")
            return
        identity = (msg["sref"], msg["event_id"], msg["begin_timestamp"], msg["end_timestamp"])
        timer_key = (msg["sref"].rstrip(":"), msg["event_id"])
        if (
            not timer_key[0]
            or any(type(msg[key]) is not int for key in ("event_id", "begin_timestamp", "end_timestamp"))
            or msg["end_timestamp"] <= msg["begin_timestamp"]
        ):
            connection.send_error(msg["id"], "event_changed", "Invalid EPG event identity.")
            return
        if timer_key in coordinator.uncertain_timer_creations or timer_key[0] in coordinator.uncertain_recurring_services:
            connection.send_error(msg["id"], "timer_uncertain", "A previous request has an uncertain outcome. Check the receiver before retrying.")
            return
        if not coordinator.last_update_success:
            connection.send_error(msg["id"], "timer_stale", "Receiver data is stale; refresh before creating a timer.")
            return
        try:
            events = [parse_event(item) for item in await coordinator.client.async_search_epg(msg["query"])]
            candidates = [
                event for event in events
                if (event["sref"].rstrip(":"), event["id"]) == timer_key
            ]
            if (
                len(candidates) != 1
                or (candidates[0]["sref"], candidates[0]["id"], candidates[0]["begin_timestamp"], candidates[0]["end_timestamp"]) != identity
                or candidates[0]["end_timestamp"] <= int(dt_util.utcnow().timestamp())
            ):
                connection.send_error(msg["id"], "event_changed", "The EPG event is no longer uniquely available.")
                return
            event = candidates[0]
            tv_service_references = await _tv_service_references(coordinator)
            if _service_identity(event["sref"]) not in tv_service_references:
                connection.send_error(
                    msg["id"],
                    "service_not_tv",
                    "EPG timer creation is available only for verified TV services.",
                )
                return
            timers = await coordinator.client.async_get_timers()
        except (OpenWebifError, InvalidResponse, asyncio.TimeoutError):
            connection.send_error(msg["id"], "timer_check_failed", "Could not verify the current EPG and timers.")
            return
        status = match_timer_status(event, timers)
        if any(
            other[0] == timer_key[0]
            and event["begin_timestamp"] < other[2]
            and event["end_timestamp"] > other[1]
            for other in coordinator.uncertain_timer_operations
        ):
            connection.send_error(msg["id"], "timer_uncertain", "Check the receiver before retrying.")
            return
        if status != "none":
            code = "timer_unknown" if status == "unknown" else "timer_exists"
            connection.send_error(msg["id"], code, "Timer status is unknown." if status == "unknown" else "A timer already exists for this event.")
            return
        # Configuration can change while the fresh receiver checks are in progress.
        if coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is not True:
            connection.send_error(msg["id"], "timer_unavailable", "Timer creation is not enabled for this receiver.")
            return
        error: OpenWebifError | None = None
        coordinator.uncertain_timer_creations.add(timer_key)
        try:
            message = await coordinator.client.async_create_epg_timer(event["sref"], event["id"])
        except OpenWebifError as err:
            error = err
            message = ""
        await coordinator.async_refresh()
        if isinstance(error, ApiError):
            coordinator.uncertain_timer_creations.discard(timer_key)
            connection.send_error(msg["id"], "timer_rejected", str(error))
            return
        timer_found = coordinator.last_update_success and match_timer_status(event, coordinator.data.timers) == "active"
        if error or not timer_found:
            code = "timer_uncertain_found" if timer_found else "timer_uncertain"
            explanation = (
                "A matching timer was found after an uncertain response. Check it on the receiver."
                if timer_found else
                "Timer creation could not be verified. Check the receiver before retrying."
            )
            connection.send_error(msg["id"], code, explanation)
            return
        coordinator.uncertain_timer_creations.discard(timer_key)
        connection.send_result(msg["id"], {"outcome": "created", "message": message})


def _recording_folder(coordinator: VuPlusCoordinator, path: str) -> dict[str, str]:
    """Register a receiver path and return only its opaque ID and final folder name."""
    path = recording_directory(path)
    token = _timer_action_token(coordinator, {"recording_directory": path})
    coordinator.recording_folders[token] = path
    return {"id": token, "name": path.rsplit("/", 1)[-1] or "/"}


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/recordings/folders",
    vol.Required("entry_id"): str,
    vol.Optional("folder_id"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
})
@websocket_api.async_response
async def websocket_recording_folders(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Discover configured roots and bookmarks without exposing filesystem paths."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    folder_id = msg.get("folder_id")
    if folder_id is not None and folder_id not in coordinator.recording_folders:
        connection.send_error(msg["id"], "invalid_folder", "Select a currently listed recording folder.")
        return
    try:
        paths = {recording_directory(path) for path in await coordinator.client.async_get_recording_locations()}
        if folder_id is not None:
            directory = coordinator.recording_folders[folder_id]
            payload = await coordinator.client.async_get_recording_directory(directory)
            if recording_directory(payload.get("directory")) != directory:
                raise InvalidResponse("Receiver returned a different directory")
            bookmarks = payload.get("bookmarks")
            if not isinstance(bookmarks, list):
                raise InvalidResponse("Invalid recording bookmarks")
            paths.update(resolve_recording_bookmark(directory, path) for path in bookmarks)
            paths.add(directory)
        folders = [_recording_folder(coordinator, path) for path in sorted(paths)]
    except (OpenWebifError, InvalidResponse):
        connection.send_error(msg["id"], "folders_error", "Could not load recording folders.")
        return
    coordinator.recording_folders_supported = True
    connection.send_result(msg["id"], {"folders": folders})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/recordings/list",
        vol.Required("entry_id"): str,
        vol.Optional("query", default=""): vol.All(str, vol.Strip, vol.Length(max=200)),
        vol.Optional("service"): vol.All(str, vol.Length(min=1, max=200)),
        vol.Optional("folder_id"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
        vol.Optional("sort", default="date_desc"): vol.In(("date_asc", "date_desc", "title")),
        vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional("limit", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
    }
)
@websocket_api.async_response
async def websocket_recordings_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return bounded recording metadata and explicitly flag stale data."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    folder_id = msg.get("folder_id")
    if folder_id is not None and folder_id not in coordinator.recording_folders:
        connection.send_error(msg["id"], "invalid_folder", "Select a currently listed recording folder.")
        return
    try:
        items = coordinator.data.recordings
        can_play = (
            can_control_receiver(connection) and coordinator.last_update_success
            and coordinator.config_entry.options.get(CONF_ENABLE_RECORDING_PLAYBACK) is True
            and not coordinator.recording_uncertain and not coordinator.playback_uncertain
            and not coordinator.receiver_control_uncertain
        )
        can_act = (
            can_control_receiver(connection) and coordinator.last_update_success
            and not coordinator.recording_uncertain
            and (action_enabled(coordinator, "delete") or action_enabled(coordinator, "stop_delete")
                 or action_enabled(coordinator, "stop") or can_play)
        )
        playback_filename = None
        playback_status_error = False
        if can_play:
            try:
                playback_filename = await coordinator.client.async_get_current_filename()
            except OpenWebifError:
                playback_status_error = True
        if folder_id is not None:
            directory = coordinator.recording_folders[folder_id]
            payload = await coordinator.client.async_get_recording_directory(directory)
            if recording_directory(payload.get("directory")) != directory:
                raise InvalidResponse("Receiver returned a different directory")
            items = tuple(payload["movies"])
        elif can_act:
            items = await load_recordings(coordinator, None)
        views = (
            recording_views(coordinator, items, await coordinator.client.async_get_timers(), playback_filename=playback_filename)
            if can_act else [parse_recording(item) for item in items]
        )
        services = sorted({service for item in views if (service := item["service"])})
        recordings = filter_recording_metadata(
            views,
            query=msg["query"],
            service=msg.get("service"),
            sort=msg["sort"],
        )
    except (OpenWebifError, InvalidResponse):
        connection.send_error(msg["id"], "recordings_error", "The recording list is invalid.")
        return
    offset = msg["offset"]
    connection.send_result(
        msg["id"],
        {
            "recordings": recordings[offset : offset + msg["limit"]],
            "total": len(recordings),
            "offset": offset,
            "services": services,
            "actions_uncertain": coordinator.recording_uncertain,
            "playback_uncertain": (
                coordinator.config_entry.options.get(CONF_ENABLE_RECORDING_PLAYBACK) is True
                and (coordinator.playback_uncertain or coordinator.receiver_control_uncertain)
            ),
            "playback_status_error": playback_status_error,
            "tmdb_enabled": coordinator.tmdb() is not None,
            "stale": not coordinator.last_update_success if folder_id is None else False,
            "last_success": dt_util.utcnow().isoformat() if folder_id is not None else coordinator.last_success.isoformat() if coordinator.last_success else None,
        },
    )


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/tmdb/search",
    vol.Required("entry_id"): str,
    vol.Required("title"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    vol.Required("language"): vol.In(("de", "en")),
})
@websocket_api.async_response
async def websocket_tmdb_search(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Search TMDB only when explicitly enabled and requested."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    client = coordinator.tmdb()
    if client is None:
        connection.send_error(msg["id"], "tmdb_disabled", "TMDB is not enabled.")
        return
    if any(ord(char) < 32 or ord(char) == 127 for char in msg["title"]):
        connection.send_error(msg["id"], "invalid_title", "Invalid movie title.")
        return
    try:
        result = await client.search(msg["title"], msg["language"])
    except TmdbError:
        connection.send_error(msg["id"], "tmdb_error", "TMDB lookup failed.")
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/tmdb/details",
    vol.Required("entry_id"): str,
    vol.Required("movie_id"): vol.All(int, vol.Range(min=1, max=2_147_483_647)),
    vol.Required("language"): vol.In(("de", "en")),
})
@websocket_api.async_response
async def websocket_tmdb_details(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Fetch details for an explicitly selected TMDB result."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    client = coordinator.tmdb()
    if client is None:
        connection.send_error(msg["id"], "tmdb_disabled", "TMDB is not enabled.")
        return
    if type(msg["movie_id"]) is not int:
        connection.send_error(msg["id"], "invalid_movie", "Invalid movie ID.")
        return
    try:
        movie = await client.details(msg["movie_id"], msg["language"])
    except TmdbError:
        connection.send_error(msg["id"], "tmdb_error", "TMDB lookup failed.")
        return
    connection.send_result(msg["id"], {"movie": movie})


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register status commands once for the integration."""
    websocket_api.async_register_command(hass, websocket_status)
    websocket_api.async_register_command(hass, websocket_receiver_status)
    websocket_api.async_register_command(hass, websocket_receiver_power)
    websocket_api.async_register_command(hass, websocket_receiver_record_now)
    websocket_api.async_register_command(hass, websocket_receiver_zap)
    websocket_api.async_register_command(hass, websocket_epg_search)
    websocket_api.async_register_command(hass, websocket_epg_bouquets)
    websocket_api.async_register_command(hass, websocket_epg_services)
    websocket_api.async_register_command(hass, websocket_epg_browse)
    websocket_api.async_register_command(hass, websocket_epg_current)
    websocket_api.async_register_command(hass, websocket_timer_create)
    websocket_api.async_register_command(hass, websocket_manual_timer_create)
    websocket_api.async_register_command(hass, websocket_timer_rename)
    websocket_api.async_register_command(hass, websocket_timer_reschedule)
    websocket_api.async_register_command(hass, websocket_timer_manage)
    websocket_api.async_register_command(hass, websocket_timers_list)
    websocket_api.async_register_command(hass, websocket_refresh)
    websocket_api.async_register_command(hass, websocket_recordings_list)
    websocket_api.async_register_command(hass, websocket_recording_folders)
    websocket_api.async_register_command(hass, websocket_recording_manage)
    websocket_api.async_register_command(hass, websocket_recording_playback)
    websocket_api.async_register_command(hass, websocket_autotimer_list)
    websocket_api.async_register_command(hass, websocket_autotimer_manage)
    websocket_api.async_register_command(hass, websocket_tmdb_search)
    websocket_api.async_register_command(hass, websocket_tmdb_details)
