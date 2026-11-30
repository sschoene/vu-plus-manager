"""Authenticated receiver status and guarded timer API."""

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .const import CAPABILITIES, CONF_ENABLE_EPG_TIMER_CREATE, DOMAIN
from .client import ApiError, OpenWebifError
from .coordinator import VuPlusCoordinator
from .epg import parse_event
from .models import InvalidResponse
from .recordings import filter_recordings
from .timers import match_timer_status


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
    connection.send_result(
        msg["id"],
        {
            "available": coordinator.last_update_success,
            "last_success": coordinator.last_success.isoformat() if coordinator.last_success else None,
            "stale": not coordinator.last_update_success,
            "capabilities": {
                name: {
                    "available": (
                        (name == "epg_search" and coordinator.epg_search_supported)
                        or (name == "timer_create" and coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is True)
                    ),
                    "reason": (
                        None
                        if (name == "epg_search" and coordinator.epg_search_supported)
                        or (name == "timer_create" and coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is True)
                        else "Not yet verified on this receiver."
                    ),
                }
                for name in CAPABILITIES
            },
        },
    )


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
    coordinator.epg_search_supported = True
    stale = not coordinator.last_update_success
    connection.send_result(
        msg["id"],
        {
            "events": [
                {
                    **event,
                    "timer_status": "unknown"
                    if stale
                    else match_timer_status(event, coordinator.data.timers),
                }
                for event in events
            ],
            "timers_stale": stale,
            "timer_create_available": (
                coordinator.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE) is True
                and connection.user is not None
                and connection.user.is_admin
            ),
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
@websocket_api.require_admin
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
        if timer_key in coordinator.uncertain_timer_creations:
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
            timers = await coordinator.client.async_get_timers()
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "timer_check_failed", "Could not verify the current EPG and timers.")
            return
        status = match_timer_status(event, timers)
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


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/recordings/list",
        vol.Required("entry_id"): str,
        vol.Optional("query", default=""): vol.All(str, vol.Strip, vol.Length(max=200)),
        vol.Optional("service"): vol.All(str, vol.Length(min=1, max=200)),
        vol.Optional("sort", default="date_desc"): vol.In(("date_asc", "date_desc", "title")),
        vol.Optional("offset", default=0): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional("limit", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
    }
)
@callback
def websocket_recordings_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return bounded recording metadata and explicitly flag stale data."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    try:
        recordings = filter_recordings(
            coordinator.data.recordings,
            query=msg["query"],
            service=msg.get("service"),
            sort=msg["sort"],
        )
    except InvalidResponse:
        connection.send_error(msg["id"], "recordings_error", "The recording list is invalid.")
        return
    offset = msg["offset"]
    connection.send_result(
        msg["id"],
        {
            "recordings": recordings[offset : offset + msg["limit"]],
            "total": len(recordings),
            "offset": offset,
            "stale": not coordinator.last_update_success,
            "last_success": coordinator.last_success.isoformat() if coordinator.last_success else None,
        },
    )


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register status commands once for the integration."""
    websocket_api.async_register_command(hass, websocket_status)
    websocket_api.async_register_command(hass, websocket_epg_search)
    websocket_api.async_register_command(hass, websocket_timer_create)
    websocket_api.async_register_command(hass, websocket_recordings_list)
