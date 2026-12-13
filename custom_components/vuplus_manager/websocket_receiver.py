"""Guarded receiver state and current-program channel switching."""

import asyncio
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .client import OpenWebifError
from .const import CONF_ENABLE_INSTANT_RECORDING, CONF_ENABLE_RECEIVER_CONTROL, CONF_ENABLE_RECEIVER_POWER, DOMAIN
from .coordinator import VuPlusCoordinator
from .epg import parse_event, parse_integer, parse_named_reference
from .models import InvalidResponse
from .websocket_auth import can_control_receiver, require_receiver_control


async def _current_event(coordinator: VuPlusCoordinator, msg: dict[str, Any]) -> str:
    """Revalidate the selected event against a fresh TV bouquet and current EPG."""
    now = int(dt_util.utcnow().timestamp())
    bouquets = await coordinator.client.async_get_bouquets("tv")
    if sum(item["ref"] == msg["bouquet"] for item in bouquets) != 1:
        raise InvalidResponse("TV bouquet is unavailable")
    services = [
        parse_named_reference(item.get("servicereference"), item.get("servicename"))
        for item in await coordinator.client.async_get_services(msg["bouquet"])
    ]
    refs = [item["ref"] for item in services]
    if len(refs) != len(set(refs)) or refs.count(msg["sref"]) != 1:
        raise InvalidResponse("TV service is unavailable or ambiguous")
    events = [parse_event(item) for item in await coordinator.client.async_get_bouquet_epg(msg["bouquet"], now)]
    active = [
        event for event in events
        if event["sref"] == msg["sref"] and event["begin_timestamp"] <= now < event["end_timestamp"]
    ]
    if len(active) != 1:
        raise InvalidResponse("Current program is unavailable or ambiguous")
    event = active[0]
    if (event["id"], event["begin_timestamp"], event["end_timestamp"]) != (
        msg["event_id"], msg["begin_timestamp"], msg["end_timestamp"]
    ):
        raise InvalidResponse("Current program has changed")
    return event["sref"]


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/receiver/status",
    vol.Required("entry_id"): str,
})
@websocket_api.async_response
async def websocket_receiver_status(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any],
) -> None:
    """Read fresh standby state and report whether this user may control the receiver."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    try:
        standby = await coordinator.client.async_get_standby()
    except OpenWebifError:
        connection.send_error(msg["id"], "receiver_status_error", "Could not read the receiver power state.")
        return
    connection.send_result(msg["id"], {
        "standby": standby,
        "control_available": coordinator.config_entry.options.get(CONF_ENABLE_RECEIVER_CONTROL) is True
        and can_control_receiver(connection) and coordinator.last_update_success
        and not coordinator.receiver_control_uncertain,
        "power_control_available": coordinator.config_entry.options.get(CONF_ENABLE_RECEIVER_POWER) is True
        and can_control_receiver(connection) and coordinator.last_update_success
        and not coordinator.receiver_control_uncertain,
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/receiver/power",
    vol.Required("entry_id"): str,
    vol.Required("expected_standby"): bool,
    vol.Required("confirm"): bool,
})
@require_receiver_control
@websocket_api.async_response
async def websocket_receiver_power(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any],
) -> None:
    """Change standby only from the confirmed, freshly checked state."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    async with coordinator.receiver_control_lock:
        if (coordinator.config_entry.options.get(CONF_ENABLE_RECEIVER_POWER) is not True
                or coordinator.receiver_control_uncertain or not coordinator.last_update_success):
            connection.send_error(msg["id"], "receiver_unavailable", "Receiver control is unavailable.")
            return
        if msg["confirm"] is not True:
            connection.send_error(msg["id"], "confirmation_required", "Confirm the receiver power change.")
            return
        try:
            standby = await coordinator.client.async_get_standby()
        except OpenWebifError:
            connection.send_error(msg["id"], "receiver_status_error", "Could not read the receiver power state.")
            return
        if standby != msg["expected_standby"]:
            connection.send_error(msg["id"], "receiver_state_changed", "Receiver power state changed; confirm again.")
            return
        if coordinator.config_entry.options.get(CONF_ENABLE_RECEIVER_POWER) is not True:
            connection.send_error(msg["id"], "receiver_unavailable", "Receiver control is not enabled.")
            return
        coordinator.receiver_control_uncertain = True
        try:
            if standby:
                await coordinator.client.async_wake_receiver()
            else:
                await coordinator.client.async_standby_receiver()
            for attempt in range(10):
                if await coordinator.client.async_get_standby() != standby:
                    coordinator.receiver_control_uncertain = False
                    connection.send_result(msg["id"], {"standby": not standby})
                    return
                if attempt < 9:
                    await asyncio.sleep(0.5)
        except OpenWebifError:
            pass
        connection.send_error(msg["id"], "receiver_uncertain", "The receiver operation could not be verified. Check the receiver before retrying.")


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/receiver/record_now",
    vol.Required("entry_id"): str,
    vol.Required("bouquet"): vol.All(str, vol.Length(min=1, max=512)),
    vol.Required("sref"): vol.All(str, vol.Length(min=1, max=512)),
    vol.Required("event_id"): vol.All(int, vol.Range(min=0)),
    vol.Required("begin_timestamp"): int,
    vol.Required("end_timestamp"): int,
    vol.Required("confirm"): bool,
})
@require_receiver_control
@websocket_api.async_response
async def websocket_receiver_record_now(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any],
) -> None:
    """Record only a verified current event on the receiver's already tuned service."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    async with coordinator.receiver_control_lock, coordinator.timer_create_lock:
        if (coordinator.config_entry.options.get(CONF_ENABLE_INSTANT_RECORDING) is not True
                or coordinator.recording_uncertain or coordinator.receiver_control_uncertain
                or not coordinator.last_update_success):
            connection.send_error(msg["id"], "recording_unavailable", "Instant recording is unavailable.")
            return
        if msg["confirm"] is not True:
            connection.send_error(msg["id"], "confirmation_required", "Confirm the instant recording.")
            return
        if any(type(msg[key]) is not int for key in ("event_id", "begin_timestamp", "end_timestamp")):
            connection.send_error(msg["id"], "event_changed", "Invalid program identity.")
            return
        try:
            service = await _current_event(coordinator, msg)
            standby = await coordinator.client.async_get_standby()
            current = await coordinator.client.async_get_current_service()
            timers = await coordinator.client.async_get_timers()
            if standby or current.rstrip(":") != service.rstrip(":"):
                connection.send_error(msg["id"], "recording_wrong_service", "The receiver must already be on the selected channel.")
                return
            for timer in timers:
                reference, state = timer.get("serviceref"), parse_integer(timer.get("state"))
                if not isinstance(reference, str) or state not in (0, 1, 2, 3):
                    raise InvalidResponse("Timer identity is unavailable")
                if reference.rstrip(":") == service.rstrip(":"):
                    eit = parse_integer(timer.get("eit"))
                    if state in (1, 2) or (state != 3 and eit == msg["event_id"]):
                        connection.send_error(msg["id"], "recording_exists", "This service or event already has a recording.")
                        return
                    if state != 3 and eit is None:
                        raise InvalidResponse("Timer event identity is unavailable")
            if (service.rstrip(":") in coordinator.uncertain_recurring_services
                    or any(key[0] == service.rstrip(":") for key in coordinator.uncertain_timer_operations)
                    or any(key[0].rstrip(":") == service.rstrip(":") for key in coordinator.uncertain_timer_creations)):
                raise InvalidResponse("Timer state is uncertain")
            await _current_event(coordinator, msg)
            if await coordinator.client.async_get_standby() or (
                await coordinator.client.async_get_current_service()
            ).rstrip(":") != service.rstrip(":"):
                connection.send_error(msg["id"], "recording_wrong_service", "The receiver is no longer on the selected channel.")
                return
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "recording_check_failed", "Could not verify the current program and timers.")
            return
        if coordinator.config_entry.options.get(CONF_ENABLE_INSTANT_RECORDING) is not True:
            connection.send_error(msg["id"], "recording_unavailable", "Instant recording is not enabled.")
            return
        if not msg["begin_timestamp"] <= int(dt_util.utcnow().timestamp()) < msg["end_timestamp"]:
            connection.send_error(msg["id"], "event_changed", "The program is no longer on air.")
            return
        coordinator.recording_uncertain = True
        try:
            started = int(dt_util.utcnow().timestamp())
            created = await coordinator.client.async_record_now()
            ref, begin, end, eit = (
                created.get("serviceref"), parse_integer(created.get("begin")),
                parse_integer(created.get("end")), parse_integer(created.get("eit")),
            )
            if (not isinstance(ref, str) or ref.rstrip(":") != service.rstrip(":")
                    or begin is None or end is None or eit != msg["event_id"]
                    or not msg["begin_timestamp"] <= begin < msg["end_timestamp"]
                    or not started - 30 <= begin <= int(dt_util.utcnow().timestamp()) + 30
                    or end != msg["end_timestamp"] or end <= begin):
                raise InvalidResponse("Receiver returned a different recording timer")
            for attempt in range(10):
                fresh = await coordinator.client.async_get_timers()
                matches = [
                    timer for timer in fresh
                    if isinstance(timer.get("serviceref"), str)
                    and timer["serviceref"].rstrip(":") == ref.rstrip(":")
                    and parse_integer(timer.get("begin")) == begin
                    and parse_integer(timer.get("end")) == end
                    and parse_integer(timer.get("eit")) == eit
                ]
                if (len(matches) == 1 and parse_integer(matches[0].get("state")) == 2
                        and parse_integer(matches[0].get("justplay")) == 0
                        and parse_integer(matches[0].get("repeated")) == 0):
                    coordinator.recording_uncertain = False
                    await coordinator.async_refresh()
                    connection.send_result(msg["id"], {"outcome": "recording"})
                    return
                if attempt < 9:
                    await asyncio.sleep(0.5)
        except (OpenWebifError, InvalidResponse):
            pass
        connection.send_error(msg["id"], "recording_uncertain", "The recording could not be verified. Check the receiver before retrying.")


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/receiver/zap",
    vol.Required("entry_id"): str,
    vol.Required("bouquet"): vol.All(str, vol.Length(min=1, max=512)),
    vol.Required("sref"): vol.All(str, vol.Length(min=1, max=512)),
    vol.Required("event_id"): vol.All(int, vol.Range(min=0)),
    vol.Required("begin_timestamp"): int,
    vol.Required("end_timestamp"): int,
    vol.Required("wake_confirmed"): bool,
})
@require_receiver_control
@websocket_api.async_response
async def websocket_receiver_zap(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any],
) -> None:
    """Switch only a freshly verified on-air TV event, with explicit standby consent."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    async with coordinator.receiver_control_lock:
        if coordinator.config_entry.options.get(CONF_ENABLE_RECEIVER_CONTROL) is not True:
            connection.send_error(msg["id"], "receiver_unavailable", "Receiver control is not enabled.")
            return
        if coordinator.receiver_control_uncertain or not coordinator.last_update_success:
            connection.send_error(msg["id"], "receiver_unavailable", "Receiver state is stale or a previous operation is uncertain.")
            return
        if any(type(msg[key]) is not int for key in ("event_id", "begin_timestamp", "end_timestamp")):
            connection.send_error(msg["id"], "event_changed", "Invalid program identity.")
            return
        try:
            service = await _current_event(coordinator, msg)
            standby = await coordinator.client.async_get_standby()
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "event_check_failed", "Could not verify the current program and receiver state.")
            return
        if standby and not msg["wake_confirmed"]:
            connection.send_error(msg["id"], "wake_confirmation_required", "Confirm waking the receiver before switching.")
            return
        if coordinator.config_entry.options.get(CONF_ENABLE_RECEIVER_CONTROL) is not True:
            connection.send_error(msg["id"], "receiver_unavailable", "Receiver control is not enabled.")
            return
        coordinator.receiver_control_uncertain = True
        try:
            if standby:
                await coordinator.client.async_wake_receiver()
                for attempt in range(10):
                    if not await coordinator.client.async_get_standby():
                        break
                    if attempt < 9:
                        await asyncio.sleep(0.5)
                else:
                    raise InvalidResponse("Receiver wakeup could not be verified")
                service = await _current_event(coordinator, msg)
                if coordinator.config_entry.options.get(CONF_ENABLE_RECEIVER_CONTROL) is not True:
                    raise InvalidResponse("Receiver control was disabled")
            elif await coordinator.client.async_get_standby():
                coordinator.receiver_control_uncertain = False
                connection.send_error(msg["id"], "wake_confirmation_required", "Receiver entered standby; confirm waking it.")
                return
            now = int(dt_util.utcnow().timestamp())
            if not msg["begin_timestamp"] <= now < msg["end_timestamp"]:
                raise InvalidResponse("Program is no longer on air")
            await coordinator.client.async_zap(service)
            for attempt in range(6):
                try:
                    current_service = await coordinator.client.async_get_current_service()
                except OpenWebifError:
                    current_service = None
                if current_service is not None and current_service.rstrip(":") == service.rstrip(":"):
                    coordinator.receiver_control_uncertain = False
                    connection.send_result(msg["id"], {"outcome": "switched"})
                    return
                if attempt < 5:
                    await asyncio.sleep(0.5)
        except (OpenWebifError, InvalidResponse):
            pass
        connection.send_error(msg["id"], "receiver_uncertain", "The receiver operation could not be verified. Check the receiver before retrying.")
