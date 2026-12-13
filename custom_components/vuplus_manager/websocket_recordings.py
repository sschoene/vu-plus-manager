"""Guarded recording deletion with fresh state and ordered verification."""

from collections import Counter
import asyncio
import hashlib
import hmac
import json
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .client import OpenWebifError
from .const import (
    CONF_ENABLE_RECORDING_DELETE, CONF_ENABLE_RECORDING_PLAYBACK, CONF_ENABLE_RECORDING_STOP,
    CONF_ENABLE_RECORDING_STOP_DELETE, DOMAIN,
)
from .coordinator import VuPlusCoordinator
from .epg import parse_integer
from .models import InvalidResponse
from .recordings import Recording, RecordingAction, RecordingIdentity, parse_recording, recording_action, recording_directory
from .websocket_auth import require_receiver_control


def action_enabled(coordinator: VuPlusCoordinator, action: str) -> bool:
    """Keep completed deletion and running stop/delete independently opted in."""
    option = {
        "delete": CONF_ENABLE_RECORDING_DELETE,
        "stop_delete": CONF_ENABLE_RECORDING_STOP_DELETE,
        "stop": CONF_ENABLE_RECORDING_STOP,
    }.get(action)
    return coordinator.config_entry.options.get(option) is True


def _token(coordinator: VuPlusCoordinator, action: RecordingAction) -> str:
    """Sign the complete server-derived identity and operation in a separate domain."""
    payload = json.dumps({"recording_action": action}, sort_keys=True, ensure_ascii=False).encode()
    return hmac.new(coordinator.timer_action_secret, payload, hashlib.sha256).hexdigest()


def _stop_action(action: RecordingAction) -> RecordingAction:
    """Derive a distinct signed stop-only action for an eligible recording."""
    return {**action, "action": "stop"}


def _playback_token(coordinator: VuPlusCoordinator, identity: RecordingIdentity) -> str:
    """Sign a recording identity separately from destructive recording actions."""
    payload = json.dumps({"recording_playback": identity}, sort_keys=True, ensure_ascii=False).encode()
    return hmac.new(coordinator.timer_action_secret, payload, hashlib.sha256).hexdigest()


def recording_choices(
    items: tuple[dict[str, Any], ...], timers: tuple[dict[str, Any], ...],
) -> list[tuple[dict[str, Any], RecordingAction]]:
    """Exclude duplicate paths or references even if only one duplicate is eligible."""
    references = Counter(item.get("serviceref") for item in items if isinstance(item.get("serviceref"), str))
    filenames = Counter(item.get("filename") for item in items if isinstance(item.get("filename"), str))
    return [
        (item, action) for item in items
        if isinstance(reference := item.get("serviceref"), str)
        and isinstance(filename := item.get("filename"), str)
        and references[reference] == 1
        and filenames[filename] == 1
        and (action := recording_action(item, timers)) is not None
    ]


def recording_views(
    coordinator: VuPlusCoordinator, items: tuple[dict[str, Any], ...], timers: tuple[dict[str, Any], ...],
    *, playback_filename: str | None = None,
) -> list[Recording]:
    """Attach opaque actions only to uniquely identified eligible receiver entries."""
    actions = {id(item): action for item, action in recording_choices(items, timers)}
    views = []
    for item in items:
        view = parse_recording(item)
        action = actions.get(id(item))
        if action is not None and action_enabled(coordinator, action["action"]):
            token = _token(coordinator, action)
            timer = action["timer"]
            if (token not in coordinator.consumed_recording_tokens and not coordinator.recording_uncertain
                    and (timer is None or timer["service"].rstrip(":") not in coordinator.uncertain_recurring_services)):
                view["action_token"], view["action"] = token, action["action"]
        if action is not None and action["action"] == "stop_delete" and action_enabled(coordinator, "stop"):
            stop_action = _stop_action(action)
            stop_token = _token(coordinator, stop_action)
            timer = action["timer"]
            if (timer is not None and stop_token not in coordinator.consumed_recording_tokens
                    and not coordinator.recording_uncertain
                    and timer["service"].rstrip(":") not in coordinator.uncertain_recurring_services):
                view["stop_token"] = stop_token
        if (playback_filename is not None and action is not None and action["action"] == "delete"
                and coordinator.config_entry.options.get(CONF_ENABLE_RECORDING_PLAYBACK) is True
                and not coordinator.playback_uncertain and not coordinator.receiver_control_uncertain
                and not coordinator.recording_uncertain):
            view["playback_token"] = _playback_token(coordinator, action["recording"])
            view["playback_active"] = playback_filename == action["recording"]["filename"]
        views.append(view)
    return views


async def load_recordings(coordinator: VuPlusCoordinator, folder_id: str | None) -> tuple[dict[str, Any], ...]:
    """Reload a registered folder and reject receiver fallback to another directory."""
    if folder_id is None:
        return await coordinator.client.async_get_recordings()
    directory = coordinator.recording_folders.get(folder_id)
    if directory is None:
        raise InvalidResponse("Unknown recording folder")
    payload = await coordinator.client.async_get_recording_directory(directory)
    if recording_directory(payload.get("directory")) != directory:
        raise InvalidResponse("Receiver returned a different recording directory")
    return tuple(payload["movies"])


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/recordings/playback",
    vol.Required("entry_id"): str,
    vol.Required("action"): vol.In(("start", "pause", "resume", "stop")),
    vol.Required("token"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
    vol.Required("confirm"): vol.All(bool, vol.In((True,))),
    vol.Optional("folder_id"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
})
@require_receiver_control
@websocket_api.async_response
async def websocket_recording_playback(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any],
) -> None:
    """Control only a uniquely identified recording on the native MoviePlayer."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    async with coordinator.receiver_control_lock, coordinator.timer_create_lock:
        if (coordinator.config_entry.options.get(CONF_ENABLE_RECORDING_PLAYBACK) is not True
                or coordinator.playback_uncertain or coordinator.receiver_control_uncertain
                or coordinator.recording_uncertain or not coordinator.last_update_success):
            connection.send_error(msg["id"], "playback_unavailable", "Recording playback is unavailable.")
            return
        try:
            items = await load_recordings(coordinator, msg.get("folder_id"))
            timers = await coordinator.client.async_get_timers()
            matches = [
                action["recording"] for _, action in recording_choices(items, timers)
                if action["action"] == "delete"
                and hmac.compare_digest(_playback_token(coordinator, action["recording"]), msg["token"])
            ]
            if len(matches) != 1:
                connection.send_error(msg["id"], "playback_changed", "The recording changed or is ambiguous.")
                return
            identity = matches[0]
            if await coordinator.client.async_get_standby():
                connection.send_error(msg["id"], "playback_standby", "Wake the receiver before starting playback.")
                return
            current = await coordinator.client.async_get_current_filename()
            if msg["action"] == "start" and current:
                connection.send_error(msg["id"], "playback_in_use", "A recording is already active on the receiver.")
                return
            if msg["action"] != "start" and current != identity["filename"]:
                connection.send_error(msg["id"], "playback_changed", "The selected recording is no longer active.")
                return
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "playback_check_failed", "Could not verify the recording and receiver state.")
            return
        if coordinator.config_entry.options.get(CONF_ENABLE_RECORDING_PLAYBACK) is not True:
            connection.send_error(msg["id"], "playback_unavailable", "Recording playback is not enabled.")
            return
        coordinator.playback_uncertain = True
        if msg["action"] == "start":
            coordinator.receiver_control_uncertain = True
        try:
            if msg["action"] == "start":
                await coordinator.client.async_zap(identity["reference"])
                for attempt in range(10):
                    if await coordinator.client.async_get_current_filename() == identity["filename"]:
                        coordinator.playback_uncertain = False
                        coordinator.receiver_control_uncertain = False
                        connection.send_result(msg["id"], {"outcome": "selected", "same_recording": True})
                        return
                    if attempt < 9:
                        await asyncio.sleep(0.5)
            else:
                await coordinator.client.async_playback_command(msg["action"])
                current = await coordinator.client.async_get_current_filename()
                coordinator.playback_uncertain = False
                connection.send_result(msg["id"], {
                    "outcome": "command_sent", "same_recording": current == identity["filename"],
                })
                return
        except OpenWebifError:
            pass
        connection.send_error(msg["id"], "playback_uncertain", "The playback operation could not be verified. Check the receiver before retrying.")


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/recordings/manage",
    vol.Required("entry_id"): str,
    vol.Required("action"): vol.In(("delete", "stop_delete", "stop")),
    vol.Required("token"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
    vol.Required("confirm"): vol.All(bool, vol.In((True,))),
    vol.Optional("folder_id"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
})
@require_receiver_control
@websocket_api.async_response
async def websocket_recording_manage(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any],
) -> None:
    """Verify identity, optionally stop a non-repeating recording, then delete it."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    # Share the timer lock so stop/delete cannot race another integration timer write.
    async with coordinator.timer_create_lock:
        if not action_enabled(coordinator, msg["action"]):
            connection.send_error(msg["id"], "recording_unavailable", "This recording action is not enabled.")
            return
        if coordinator.recording_uncertain:
            connection.send_error(msg["id"], "recording_uncertain", "Check the receiver; recording writes are blocked until integration reload.")
            return
        if not coordinator.last_update_success:
            connection.send_error(msg["id"], "recording_stale", "Receiver data is stale.")
            return
        try:
            items = await load_recordings(coordinator, msg.get("folder_id"))
            timers = await coordinator.client.async_get_timers()
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "recording_check_failed", "Could not check the current recording and timer lists.")
            return
        choices = recording_choices(items, timers)
        if msg["action"] == "stop":
            choices = [(item, _stop_action(action)) for item, action in choices if action["action"] == "stop_delete"]
        matches = [
            (item, action) for item, action in choices
            if action["action"] == msg["action"] and hmac.compare_digest(_token(coordinator, action), msg["token"])
        ]
        if len(matches) != 1 or msg["token"] in coordinator.consumed_recording_tokens:
            connection.send_error(msg["id"], "recording_changed", "The recording changed, is ambiguous or is not eligible. Refresh first.")
            return
        item, action = matches[0]
        timer = action["timer"]
        key = (timer["service"].rstrip(":"), timer["begin"], timer["end"]) if timer else None
        if key is not None and (key in coordinator.uncertain_timer_operations or key[0] in coordinator.uncertain_recurring_services):
            connection.send_error(msg["id"], "recording_stop_uncertain", "The associated timer has an uncertain operation. Check the receiver.")
            return
        if not action_enabled(coordinator, msg["action"]):
            connection.send_error(msg["id"], "recording_unavailable", "This recording action is not enabled.")
            return
        coordinator.recording_uncertain = True
        stopped = False
        stage = "stop" if timer else "delete"
        try:
            if timer is not None and key is not None:
                coordinator.uncertain_timer_operations.add(key)
                await coordinator.client.async_change_timer_state("delete", timer["service"], timer["begin"], timer["end"])
                after = await coordinator.client.async_get_timers()
                if any(
                    isinstance(other.get("serviceref"), str)
                    and (":".join(other["serviceref"].split(":")[:11]).rstrip(":"), parse_integer(other.get("begin")), parse_integer(other.get("end"))) == key
                    for other in after
                ) or recording_action(item, after) != {**action, "action": "delete", "timer": None}:
                    raise InvalidResponse("Stopping the recording could not be verified")
                stopped = True
                coordinator.uncertain_timer_operations.discard(key)
            if msg["action"] == "stop":
                fresh_items = await load_recordings(coordinator, msg.get("folder_id"))
                expected = {**action, "action": "delete", "timer": None}
                if sum(candidate == expected for _, candidate in recording_choices(fresh_items, after)) != 1:
                    raise InvalidResponse("The stopped recording could not be verified")
                coordinator.consumed_recording_tokens.add(msg["token"])
                coordinator.recording_uncertain = False
                await coordinator.async_refresh()
                connection.send_result(msg["id"], {"outcome": "stopped", "stopped": True})
                return
            stage = "delete"
            # Recheck both identities after stop and immediately before deletion.
            fresh_items = await load_recordings(coordinator, msg.get("folder_id"))
            fresh_timers = await coordinator.client.async_get_timers()
            expected = {**action, "action": "delete", "timer": None}
            if sum(candidate == expected for _, candidate in recording_choices(fresh_items, fresh_timers)) != 1:
                raise InvalidResponse("The recording changed before deletion")
            if not action_enabled(coordinator, msg["action"]):
                raise InvalidResponse("The recording capability was disabled")
            await coordinator.client.async_delete_recording(action["recording"]["reference"])
            remaining = await load_recordings(coordinator, msg.get("folder_id"))
            if any(
                other.get("serviceref") == action["recording"]["reference"]
                or other.get("filename") == action["recording"]["filename"] for other in remaining
            ):
                raise InvalidResponse("Recording deletion could not be verified")
        except (OpenWebifError, InvalidResponse):
            code = ("recording_stop_uncertain" if msg["action"] == "stop"
                    else "recording_stopped_delete_failed" if stopped
                    else "recording_stop_uncertain" if stage == "stop" else "recording_uncertain")
            message = (
                "The recording was stopped, but deletion failed or is unverified. Check the receiver."
                if stopped and msg["action"] != "stop" else "The operation is uncertain. Check the receiver before retrying."
            )
            await coordinator.async_refresh()
            connection.send_error(msg["id"], code, message)
            return
        coordinator.consumed_recording_tokens.add(msg["token"])
        coordinator.recording_uncertain = False
        await coordinator.async_refresh()
        connection.send_result(msg["id"], {"outcome": "deleted", "stopped": stopped})
