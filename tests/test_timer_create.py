"""Tests for guarded EPG timer creation through Home Assistant."""

import asyncio
from unittest.mock import AsyncMock, patch

from aiohttp import web
import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vuplus_manager.client import ApiError, ConnectionError
from custom_components.vuplus_manager.const import CONF_SCHEME, DOMAIN
from custom_components.vuplus_manager.models import ReceiverData

pytest_plugins = "pytest_homeassistant_custom_component"

EVENT = {
    "id": 42, "sref": "service:", "title": "Test",
    "begin_timestamp": 4102444800, "duration_sec": 3600,
}
MANUAL = {
    "serviceref": "service:", "servicename": "Station", "name": "Manual",
    "begin": 4102444800, "end": 4102448400, "disabled": 1,
    "state": 3, "repeated": 0, "cancelled": False, "eit": 0, "justplay": 0,
}
EDITABLE = {
    **MANUAL, "eit": 15142, "description": "Test description", "tags": "",
    "dirname": "None", "afterevent": 3, "vpsplugin_enabled": False,
    "vpsplugin_overwrite": False, "vpsplugin_time": -1, "autoadjust": 0,
    "always_zap": -1, "dontsave": 0, "allow_duplicate": 1, "asrefs": "",
    "filename": None,
}
TIMER = {
    "serviceref": "service:", "eit": 42, "disabled": 0,
    "begin": 4102444500, "end": 4102449000,
}
REQUEST = {
    "type": f"{DOMAIN}/timer/create",
    "query": "Test", "sref": "service:", "event_id": 42,
    "begin_timestamp": 4102444800, "end_timestamp": 4102448400,
    "confirm": True,
}


@pytest.mark.asyncio
@pytest.mark.parametrize(("disabled", "state"), [(0, 0), (1, 3)])
async def test_rename_is_opt_in_and_preserves_receiver_fields(hass, hass_ws_client, hass_read_only_access_token, disabled, state):
    """Only admins may rename a uniquely identified timer with the verified profile."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    timers = [{**EDITABLE, "disabled": disabled, "state": state, "name": "Formel 1 Großer Preis"}]

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    async def rename(identity, name):
        assert identity["description"] == "Test description"
        assert identity["disabled"] == disabled
        timers[0]["name"] = name
        return "OK"

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", side_effect=rename, create=True) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        user_ws = await hass_ws_client(access_token=hass_read_only_access_token)
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        assert "edit_token" not in (await ws.receive_json())["result"]["timers"][0]
        hass.config_entries.async_update_entry(entry, options={"enable_timer_edit": True})
        await user_ws.send_json_auto_id(listing.copy())
        assert "edit_token" not in (await user_ws.receive_json())["result"]["timers"][0]
        await ws.send_json_auto_id(listing.copy())
        timer = (await ws.receive_json())["result"]["timers"][0]
        token = timer["edit_token"]
        assert "Test description" not in str(timer)
        request = {"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                   "token": token, "name": "Renamed ÄÖÜäöüß", "confirm": True}
        await user_ws.send_json_auto_id(request.copy())
        assert not (await user_ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        hass.config_entries.async_update_entry(entry, options={"enable_timer_edit": False})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_unavailable"
        hass.config_entries.async_update_entry(entry, options={"enable_timer_edit": True})
        timers[0]["description"] = "Changed elsewhere"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        write.assert_not_awaited()
        timers[0]["description"] = "Test description"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "renamed"
        assert timers[0]["name"] == "Renamed ÄÖÜäöüß"
        assert timers[0]["description"] == "Test description"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(("disabled", "state", "name"), [(1, 3, "Manual"), (0, 0, "Formel 1 Großer Preis")])
async def test_reschedule_timer_checks_and_verifies_times(hass, hass_ws_client, hass_read_only_access_token, disabled, state, name):
    """Only reschedule a verified timer after checking conflicts and both identities."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    timers = [{**EDITABLE, "disabled": disabled, "state": state, "name": name}]

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    async def reschedule(identity, begin, end):
        assert identity["description"] == "Test description"
        assert identity["disabled"] == disabled
        assert identity["name"] == name
        timers[0].update(begin=begin, end=end)
        return "OK"

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer", side_effect=reschedule, create=True) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        request = {"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id,
                   "token": token, "begin": "2100-01-01T00:01", "end": "2100-01-01T01:01", "confirm": True}
        user_ws = await hass_ws_client(access_token=hass_read_only_access_token)
        await user_ws.send_json_auto_id(request.copy())
        assert not (await user_ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        hass.config_entries.async_update_entry(entry, options={"enable_timer_edit": True})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_unavailable"
        hass.config_entries.async_update_entry(entry, options={"enable_timer_edit": True, "enable_timer_reschedule": True})
        timers[0]["description"] = "Changed elsewhere"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["description"] = "Test description"
        timers.append({**MANUAL, "begin": EDITABLE["begin"] + 60, "end": EDITABLE["end"] + 60})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_exists"
        timers.pop()
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "rescheduled"
        assert timers[0]["begin"] == EDITABLE["begin"] + 60
        assert timers[0]["end"] == EDITABLE["end"] + 60
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(("disabled", "state"), [(1, 3), (0, 0)])
async def test_reschedule_unexpected_preserved_field_blocks_retry(hass, hass_ws_client, disabled, state):
    """Do not report success if the receiver changed a preserved field."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    timers = [{**EDITABLE, "disabled": disabled, "state": state, "name": "Großer Preis"}]

    async def reschedule(identity, begin, end):
        timers[0].update(begin=begin, end=end, description="Unexpected")

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData(tuple(timers), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer",
              side_effect=reschedule) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        request = {"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id, "token": token,
                   "begin": "2100-01-01T00:01", "end": "2100-01-01T01:01", "confirm": True}
        await ws.send_json_auto_id(request)
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        keys = hass.data[DOMAIN][entry.entry_id].uncertain_timer_operations
        assert ("service", EDITABLE["begin"], EDITABLE["end"]) in keys
        assert ("service", EDITABLE["begin"] + 60, EDITABLE["end"] + 60) in keys
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(("timer_change", "begin", "end", "expected"), [
    ({}, "2100-01-01T00:00", "2100-01-01T01:00", "invalid_time"),
    ({}, "2100-01-01T01:00", "2100-01-01T00:00", "invalid_time"),
    ({"begin": 4102444801}, "2100-01-01T00:01", "2100-01-01T01:01", "timer_changed"),
])
async def test_reschedule_rejects_unverified_or_invalid_changes(hass, hass_ws_client, timer_change, begin, end, expected):
    """Reject no-op, invalid and sub-minute original intervals."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    timer = {**EDITABLE, **timer_change}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              new_callable=AsyncMock, return_value=(timer,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer",
              new_callable=AsyncMock) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id,
                                    "token": token, "begin": begin, "end": end, "confirm": True})
        assert (await ws.receive_json())["error"]["code"] == expected
        write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_reschedule_error_blocks_old_and_new_timer_keys(hass, hass_ws_client):
    """A rejected edit may mutate the timer before returning an error."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((EDITABLE,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              new_callable=AsyncMock, return_value=(EDITABLE,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer",
              new_callable=AsyncMock, side_effect=ApiError("conflict"), create=True) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        request = {"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id,
                   "token": token, "begin": "2100-01-01T00:01", "end": "2100-01-01T01:01", "confirm": True}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        keys = hass.data[DOMAIN][entry.entry_id].uncertain_timer_operations
        assert ("service", EDITABLE["begin"], EDITABLE["end"]) in keys
        assert ("service", EDITABLE["begin"] + 60, EDITABLE["end"] + 60) in keys
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_rename_rejected_result_is_uncertain_and_cannot_be_retried(hass, hass_ws_client):
    """A receiver rejection may still have changed a timer, so do not retry."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((EDITABLE,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              new_callable=AsyncMock, return_value=(EDITABLE,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer",
              new_callable=AsyncMock, side_effect=ApiError("conflict"), create=True) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        request = {"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                   "token": token, "name": "Renamed", "confirm": True}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_rename_refuses_invalid_duplicate_and_stale(hass, hass_ws_client):
    """Reject invalid input, ambiguous identities and stale coordinator data."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    timers = [EDITABLE.copy()]

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", new_callable=AsyncMock) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        request = {"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                   "token": token, "name": "Renamed", "confirm": True}
        for invalid in ("", "Renamed\nx", "é", EDITABLE["name"]):
            await ws.send_json_auto_id({**request, "name": invalid})
            assert not (await ws.receive_json())["success"]
        timers.append({**EDITABLE, "name": "Another"})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers.pop()
        coordinator = hass.data[DOMAIN][entry.entry_id]
        coordinator.last_update_success = False
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_stale"
        write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_rename_unexpected_post_write_properties_remain_uncertain(hass, hass_ws_client):
    """Do not report success or allow another write when preserved fields change."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    timers = [EDITABLE.copy()]

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    async def rename(_identity, name):
        timers[0].update(name=name, description="Unexpected")

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", side_effect=rename) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                                    "token": token, "name": "Renamed", "confirm": True})
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(listing.copy())
        assert "edit_token" not in (await ws.receive_json())["result"]["timers"][0]
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [
    {"disabled": 0, "state": 2}, {"disabled": 1, "state": 0}, {"repeated": 1}, {"tags": "tag"}, {"dirname": "/custom"},
    {"vpsplugin_enabled": True}, {"vpsplugin_overwrite": True},
    {"description": "Umlaut \N{LATIN SMALL LETTER A WITH DIAERESIS}"}, {"autoadjust": 1},
    {"name": "Unverified \N{LATIN SMALL LETTER E WITH ACUTE}"},
    {"afterevent": 0}, {"always_zap": 1}, {"eit": None},
])
async def test_rename_is_not_offered_for_unverified_profiles(hass, hass_ws_client, change):
    """Never expose edit actions when timer properties have not been verified."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               new_callable=AsyncMock, return_value=ReceiverData(({**EDITABLE, **change},), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        assert "edit_token" not in (await ws.receive_json())["result"]["timers"][0]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_timer_delete_is_guarded_and_does_not_allow_toggle(hass, hass_ws_client, hass_read_only_access_token):
    """Allow deletion of a uniquely identified EPG timer without enabling toggling."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timers = [{**MANUAL, "eit": 42, "disabled": 0, "state": 0}]

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    async def delete(action, _service, _begin, _end):
        assert action == "delete"
        timers.clear()

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state", side_effect=delete) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        user_ws = await hass_ws_client(access_token=hass_read_only_access_token)
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await user_ws.send_json_auto_id(listing.copy())
        assert "delete_token" not in (await user_ws.receive_json())["result"]["timers"][0]
        await ws.send_json_auto_id(listing.copy())
        timer = (await ws.receive_json())["result"]["timers"][0]
        assert "action_token" not in timer
        token = timer["delete_token"]
        request = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                   "action": "delete", "token": token, "confirm": True}
        await user_ws.send_json_auto_id(request.copy())
        assert not (await user_ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "action": "toggle"})
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["eit"] = 43
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["eit"] = 42
        timers.append(timers[0].copy())
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers.pop()
        write.assert_not_awaited()
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "deleted"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_uncertain_epg_timer_deletion_blocks_retry(hass, hass_ws_client):
    """A timed-out deletion must not be sent again without reconciliation."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timer = {**MANUAL, "eit": 42, "disabled": 0, "state": 0}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              new_callable=AsyncMock, return_value=(timer,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state",
              new_callable=AsyncMock, side_effect=ConnectionError("timeout")) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["delete_token"]
        request = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                   "action": "delete", "token": token, "confirm": True}
        for _ in range(2):
            await ws.send_json_auto_id(request.copy())
            assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(listing.copy())
        assert "delete_token" not in (await ws.receive_json())["result"]["timers"][0]
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [{"repeated": 1}, {"state": 2}, {"cancelled": True}, {"eit": None}])
async def test_epg_timer_delete_not_offered_for_ineligible_timers(hass, hass_ws_client, change):
    """Do not offer EPG deletion for recurring, running or unknown timers."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timer = {**MANUAL, "eit": 42, "disabled": 0, "state": 0, **change}
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               new_callable=AsyncMock, return_value=ReceiverData((timer,), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        assert "delete_token" not in (await ws.receive_json())["result"]["timers"][0]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_manual_timer_actions_are_guarded_and_verified(hass, hass_ws_client, hass_read_only_access_token):
    """Expose actions only to opted-in admins and recheck identity before writes."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    timers = [MANUAL.copy()]

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    async def get_timers():
        return tuple(timers)

    async def change(action, service, begin, end):
        assert (service, begin, end) == ("service:", MANUAL["begin"], MANUAL["end"])
        if action == "delete":
            timers.clear()
        else:
            timers[0].update(disabled=0, state=0)
        return "OK"

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=get_timers),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state", side_effect=change) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        user_ws = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(request.copy())
        assert "action_token" not in (await ws.receive_json())["result"]["timers"][0]
        hass.config_entries.async_update_entry(entry, options={"enable_timer_management": True})
        await user_ws.send_json_auto_id(request.copy())
        assert "action_token" not in (await user_ws.receive_json())["result"]["timers"][0]
        await ws.send_json_auto_id(request.copy())
        timer = (await ws.receive_json())["result"]["timers"][0]
        token = timer["action_token"]
        assert "service:" not in str(timer)
        action = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                  "action": "toggle", "token": token, "confirm": True}
        await user_ws.send_json_auto_id(action.copy())
        assert not (await user_ws.receive_json())["success"]
        await ws.send_json_auto_id({**action, "confirm": False})
        assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({**action, "token": "0" * 64})
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        write.assert_not_awaited()
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "toggled"
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        await ws.send_json_auto_id(request.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["action_token"]
        await ws.send_json_auto_id({**action, "action": "delete", "token": token})
        assert (await ws.receive_json())["result"]["outcome"] == "deleted"
        assert not timers
        assert write.await_count == 2
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_timer_manage_blocks_ambiguous_and_uncertain_writes(hass, hass_ws_client):
    """Reject duplicate or repeating timers and never retry an uncertain toggle."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timers = [MANUAL.copy()]

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state",
              new_callable=AsyncMock, side_effect=ConnectionError("timeout")) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["action_token"]
        action = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                  "action": "toggle", "token": token, "confirm": True}
        timers.append(MANUAL.copy())
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers.pop()
        for repeated in (1, 36, 127):
            timers[0]["repeated"] = repeated
            await ws.send_json_auto_id(action.copy())
            assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["repeated"] = 0
        timers[0]["state"] = 2
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["state"] = 3
        timers[0]["eit"] = 42
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["eit"] = 0
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_reported_success_without_state_change_is_uncertain(hass, hass_ws_client):
    """A positive response is not enough to claim a toggle succeeded."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((MANUAL,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              new_callable=AsyncMock, return_value=(MANUAL,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state",
              new_callable=AsyncMock, return_value="OK") as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["action_token"]
        action = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                  "action": "toggle", "token": token, "confirm": True}
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(action.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("event_id", [0, 15142, None, -1])
async def test_manual_create_validates_service_and_verifies_disabled_timer(hass, hass_ws_client, hass_read_only_access_token, event_id):
    """Create only for a current TV service and confirm the receiver's resulting state."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    await hass.config.async_set_time_zone("UTC")
    timers = []

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    async def create(service, begin, end, name):
        timers.append({**MANUAL, "serviceref": service, "begin": begin, "end": end, "name": name, "eit": event_id})
        return "OK"

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock,
              return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock,
              return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_manual_timer", side_effect=create) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        user_ws = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/timer/manual_create", "entry_id": entry.entry_id,
                   "bouquet": "bouquet:", "sref": "service:", "name": "Manual",
                   "begin": "2100-01-01T00:00", "end": "2100-01-01T01:00", "confirm": True}
        await user_ws.send_json_auto_id(request.copy())
        assert not (await user_ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "sref": "unknown:"})
        assert (await ws.receive_json())["error"]["code"] == "invalid_service"
        await ws.send_json_auto_id({**request, "end": request["begin"]})
        assert (await ws.receive_json())["error"]["code"] == "invalid_time"
        await ws.send_json_auto_id(request.copy())
        result = await ws.receive_json()
        if event_id is None or event_id < 0:
            assert result["error"]["code"] == "timer_uncertain"
            write.assert_awaited_once()
            assert await hass.config_entries.async_unload(entry.entry_id)
            return
        assert result["result"]["outcome"] == "created_disabled"
        assert timers[0]["disabled"] == 1
        if event_id:
            await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
            assert "action_token" not in (await ws.receive_json())["result"]["timers"][0]
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_exists"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("repeat", [16, 80, 127])
async def test_manual_recurring_create_verifies_mask_and_rejects_conflicts(hass, hass_ws_client, hass_read_only_access_token, repeat):
    """Create a disabled recurring timer only after validating its weekday and service."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    await hass.config.async_set_time_zone("UTC")
    timers = []

    async def create(service, begin, end, name, repeated):
        timers.append({**MANUAL, "serviceref": service, "begin": begin, "end": end,
                       "name": name, "repeated": repeated})

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData(tuple(timers), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_manual_timer",
              side_effect=create) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        user_ws = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/timer/manual_create", "entry_id": entry.entry_id,
                   "bouquet": "bouquet:", "sref": "service:", "name": "Manual",
                   "begin": "2100-01-01T00:00", "end": "2100-01-01T01:00",
                   "confirm": True, "repeated": repeat}
        await user_ws.send_json_auto_id(request.copy())
        assert not (await user_ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "repeated": 1})
        assert (await ws.receive_json())["error"]["code"] == "invalid_repeat"
        await ws.send_json_auto_id({**request, "repeated": 128})
        assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "repeated": True})
        assert not (await ws.receive_json())["success"]
        timers.append({**MANUAL, "begin": MANUAL["begin"] + 86400, "end": MANUAL["end"] + 86400})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_unknown"
        timers.clear()
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "created_disabled"
        assert timers[0]["repeated"] == repeat and timers[0]["disabled"] == 1
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_uncertain_recurring_creation_blocks_later_service_writes(hass, hass_ws_client):
    """An uncertain recurring timer may overlap future writes on its service."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True, "enable_epg_timer_create": True})
    entry.add_to_hass(hass)
    await hass.config.async_set_time_zone("UTC")
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              new_callable=AsyncMock, return_value=()),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_manual_timer",
              new_callable=AsyncMock, side_effect=ConnectionError("timeout")) as write,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer",
              new_callable=AsyncMock) as epg_write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/timer/manual_create", "entry_id": entry.entry_id,
                   "bouquet": "bouquet:", "sref": "service:", "name": "Manual",
                   "begin": "2100-01-01T00:00", "end": "2100-01-01T01:00",
                   "confirm": True, "repeated": 16}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id({**request, "repeated": 0, "begin": "2100-01-02T00:00", "end": "2100-01-02T01:00"})
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id({**REQUEST, "entry_id": entry.entry_id})
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        write.assert_awaited_once()
        epg_write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_recurring_creation_rejects_mismatched_receiver_mask(hass, hass_ws_client):
    """A positive response with a different recurrence is not a verified creation."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    await hass.config.async_set_time_zone("UTC")
    timers = []

    async def create(service, begin, end, name, repeated):
        timers.append({**MANUAL, "serviceref": service, "begin": begin, "end": end,
                       "name": name, "repeated": 127})

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData(tuple(timers), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_manual_timer",
              side_effect=create) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/timer/manual_create", "entry_id": entry.entry_id,
                   "bouquet": "bouquet:", "sref": "service:", "name": "Manual",
                   "begin": "2100-01-01T00:00", "end": "2100-01-01T01:00",
                   "confirm": True, "repeated": 16}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_manual_creation_uncertainty_blocks_overlapping_retry(hass, hass_ws_client):
    """Prevent overlapping retries after a timeout even if the end changes."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True, "enable_epg_timer_create": True})
    entry.add_to_hass(hass)
    await hass.config.async_set_time_zone("UTC")
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", new_callable=AsyncMock, return_value=()),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock,
              return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock,
              return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_manual_timer",
              new_callable=AsyncMock, side_effect=ConnectionError("timeout")) as write,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
              new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer",
              new_callable=AsyncMock) as epg_write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/timer/manual_create", "entry_id": entry.entry_id,
                   "bouquet": "bouquet:", "sref": "service:", "name": "Manual",
                   "begin": "2100-01-01T00:00", "end": "2100-01-01T01:00", "confirm": True}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id({**request, "end": "2100-01-01T02:00"})
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id({**REQUEST, "entry_id": entry.entry_id})
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        write.assert_awaited_once()
        epg_write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    """Allow the custom integration to load in HA tests."""
    return enable_custom_integrations


@pytest.mark.asyncio
async def test_create_requires_opt_in_and_confirms_fresh_timer(hass, hass_ws_client):
    """Default off; when enabled, check fresh data and verify the resulting timer."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, side_effect=[ReceiverData((), ()), ReceiverData((TIMER,), ())]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              new_callable=AsyncMock, return_value=()) as timers,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
              new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer",
              new_callable=AsyncMock, return_value="Created") as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {**REQUEST, "entry_id": entry.entry_id}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_unavailable"
        create.assert_not_awaited()
        hass.config_entries.async_update_entry(entry, options={"enable_epg_timer_create": True})
        await ws.send_json_auto_id(request.copy())
        result = await ws.receive_json()
        assert result["success"]
        assert result["result"]["outcome"] == "created"
        timers.assert_awaited_once()
        create.assert_awaited_once_with("service:", 42)
        assert hass.data[DOMAIN][entry.entry_id].data.timers == (TIMER,)
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("events", "timers", "expected"),
    [
        ((), (), "event_changed"),
        ((EVENT, EVENT), (), "event_changed"),
        ((EVENT, {**EVENT, "begin_timestamp": EVENT["begin_timestamp"] + 1}), (), "event_changed"),
        ((EVENT,), (TIMER,), "timer_exists"),
        ((EVENT,), ({"serviceref": "service:", "eit": 99},), "timer_unknown"),
        ((EVENT,), ({
            **TIMER, "eit": 99, "repeated": 127,
            "begin": EVENT["begin_timestamp"] - 7 * 86400,
            "end": EVENT["begin_timestamp"] - 7 * 86400 + 3600,
        },), "timer_unknown"),
    ],
)
async def test_rejects_unverified_event_and_duplicates(hass, hass_ws_client, events, timers, expected):
    """Reject ambiguous identities, existing timers and uncertain timer lists."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80}, options={"enable_epg_timer_create": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", new_callable=AsyncMock, return_value=timers),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg", new_callable=AsyncMock, return_value=events),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer", new_callable=AsyncMock) as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({**REQUEST, "entry_id": entry.entry_id})
        assert (await ws.receive_json())["error"]["code"] == expected
        create.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_options_default_off_and_enable(hass):
    """Require the administrator to opt in on this entry."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        assert flow["type"] == FlowResultType.FORM
        assert flow["data_schema"]({}) == {"enable_epg_timer_create": False, "enable_timer_management": False, "enable_timer_edit": False, "enable_timer_reschedule": False, "enable_autotimer_management": False, "enable_recording_delete": False, "enable_recording_stop_delete": False}
        result = await hass.config_entries.options.async_configure(flow["flow_id"], {"enable_epg_timer_create": True, "enable_timer_management": False, "enable_timer_edit": True, "enable_timer_reschedule": True, "enable_autotimer_management": True, "enable_recording_delete": True, "enable_recording_stop_delete": True})
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert entry.options["enable_epg_timer_create"] is True
        assert entry.options["enable_timer_edit"] is True
        assert entry.options["enable_timer_reschedule"] is True
        assert entry.options["enable_autotimer_management"] is True
        assert entry.options["enable_recording_delete"] is True
        assert entry.options["enable_recording_stop_delete"] is True
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_non_admin_and_invalid_requests_never_write(hass, hass_ws_client, hass_read_only_access_token):
    """Enforce authorization and explicit confirmation on the server."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80}, options={"enable_epg_timer_create": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer", new_callable=AsyncMock) as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        user_ws = await hass_ws_client(access_token=hass_read_only_access_token)
        await user_ws.send_json_auto_id({**REQUEST, "entry_id": entry.entry_id})
        assert not (await user_ws.receive_json())["success"]
        admin_ws = await hass_ws_client()
        for changes in ({"confirm": False}, {"event_id": True}, {"sref": ":"}):
            await admin_ws.send_json_auto_id({**REQUEST, **changes, "entry_id": entry.entry_id})
            assert not (await admin_ws.receive_json())["success"]
        create.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_concurrent_requests_are_serialized(hass, hass_ws_client):
    """After the first write, the second request must see the fresh timer."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80}, options={"enable_epg_timer_create": True})
    entry.add_to_hass(hass)
    created = False

    async def create_timer(*_args):
        nonlocal created
        await asyncio.sleep(0.01)
        created = True
        return "Created"

    async def timers():
        return (TIMER,) if created else ()

    async def snapshot():
        return ReceiverData((TIMER,) if created else (), ())

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=timers),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg", new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer", new_callable=AsyncMock, side_effect=create_timer) as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws1, ws2 = await hass_ws_client(), await hass_ws_client()
        request = {**REQUEST, "entry_id": entry.entry_id}
        await asyncio.gather(ws1.send_json_auto_id(request.copy()), ws2.send_json_auto_id(request.copy()))
        replies = await asyncio.gather(ws1.receive_json(), ws2.receive_json())
        assert sum(reply["success"] for reply in replies) == 1
        assert next(reply for reply in replies if not reply["success"])["error"]["code"] == "timer_exists"
        create.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(("failure", "error"), [
    (ApiError("Receiver conflict"), "timer_rejected"),
    (ConnectionError("timeout"), "timer_uncertain"),
])
async def test_write_failures_do_not_claim_success(hass, hass_ws_client, failure, error):
    """Refresh after failures and never blindly retry an uncertain request."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80}, options={"enable_epg_timer_create": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())) as snapshot,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", new_callable=AsyncMock, return_value=()),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg", new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer", new_callable=AsyncMock, side_effect=failure) as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {**REQUEST, "entry_id": entry.entry_id}
        await ws.send_json_auto_id(request.copy())
        result = await ws.receive_json()
        assert result["error"]["code"] == error
        if error == "timer_rejected":
            assert "Receiver conflict" in result["error"]["message"]
        else:
            await ws.send_json_auto_id(request.copy())
            assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        create.assert_awaited_once()
        assert snapshot.await_count == 2
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_timeout_reconciles_matching_timer_without_claiming_success(hass, hass_ws_client):
    """Report a matching timer after a timeout as uncertain, and prevent retry."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80}, options={"enable_epg_timer_create": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, side_effect=[ReceiverData((), ()), ReceiverData((TIMER,), ())]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", new_callable=AsyncMock, return_value=()),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg", new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer", new_callable=AsyncMock, side_effect=ConnectionError("timeout")) as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {**REQUEST, "entry_id": entry.entry_id}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain_found"
        await ws.send_json_auto_id({**request, "sref": "service"})
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        create.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure_point", ["stale", "timer_read", "unconfirmed"])
async def test_failed_checks_and_unconfirmed_writes(hass, hass_ws_client, failure_point):
    """Block stale and failed checks, and do not claim an unconfirmed write succeeded."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80}, options={"enable_epg_timer_create": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", new_callable=AsyncMock, side_effect=ConnectionError("offline") if failure_point == "timer_read" else None, return_value=()),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg", new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer", new_callable=AsyncMock, return_value="Created") as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        if failure_point == "stale":
            hass.data[DOMAIN][entry.entry_id].last_update_success = False
        ws = await hass_ws_client()
        await ws.send_json_auto_id({**REQUEST, "entry_id": entry.entry_id})
        result = await ws.receive_json()
        assert result["error"]["code"] == {"stale": "timer_stale", "timer_read": "timer_check_failed", "unconfirmed": "timer_uncertain"}[failure_point]
        assert create.await_count == (1 if failure_point == "unconfirmed" else 0)
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.enable_socket
async def test_timer_create_through_local_receiver_stub(hass, hass_ws_client, aiohttp_server):
    """Exercise the full WebSocket-to-OpenWebif path against a local stub."""
    receiver_timers = []

    async def timer_list(_request):
        return web.json_response({"timers": receiver_timers})

    async def movies(_request):
        return web.json_response({"movies": []})

    async def search(request):
        assert request.query["search"] == "Test"
        return web.json_response({"events": [EVENT]})

    async def create(request):
        assert request.query["sRef"] == "service:"
        assert request.query["eventid"] == "42"
        receiver_timers.append(TIMER)
        return web.json_response({"result": True, "message": "Created"})

    app = web.Application()
    app.router.add_get("/api/timerlist", timer_list)
    app.router.add_get("/api/movielist", movies)
    app.router.add_get("/api/epgsearch", search)
    app.router.add_get("/api/timeraddbyeventid", create)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={"enable_epg_timer_create": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    ws = await hass_ws_client()
    request = {**REQUEST, "entry_id": entry.entry_id}
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["result"]["outcome"] == "created"
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["error"]["code"] == "timer_exists"
    assert len(receiver_timers) == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.enable_socket
@pytest.mark.parametrize(("disabled", "state"), [(0, 0), (1, 3)])
async def test_rename_through_local_receiver_stub(hass, hass_ws_client, aiohttp_server, disabled, state):
    """Exercise the actual WebSocket and HTTP rename path with a local receiver."""
    receiver_timer = {**EDITABLE, "disabled": disabled, "state": state}

    async def timers(_request):
        return web.json_response({"timers": [receiver_timer]})

    async def movies(_request):
        return web.json_response({"movies": []})

    async def rename(request):
        assert request.query["description"] == receiver_timer["description"]
        assert request.query["disabled"] == str(disabled)
        assert request.query["vpsplugin_overwrite"] == "0"
        assert request.query["channelOld"] == receiver_timer["serviceref"]
        receiver_timer["name"] = request.query["name"]
        return web.json_response({"result": True, "message": "Renamed"})

    app = web.Application()
    app.router.add_get("/api/timerlist", timers)
    app.router.add_get("/api/movielist", movies)
    app.router.add_get("/api/timerchange", rename)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={"enable_timer_edit": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    ws = await hass_ws_client()
    await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
    token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
    await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                                "token": token, "name": "Renamed", "confirm": True})
    assert (await ws.receive_json())["result"]["outcome"] == "renamed"
    assert receiver_timer["name"] == "Renamed"
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.enable_socket
async def test_manual_timer_flow_through_local_receiver_stub(hass, hass_ws_client, aiohttp_server):
    """Exercise manual create, toggle and delete through the actual HTTP client."""
    receiver_timers = []
    await hass.config.async_set_time_zone("UTC")

    async def timers(_request):
        return web.json_response({"timers": receiver_timers})

    async def movies(_request):
        return web.json_response({"movies": []})

    async def bouquets(_request):
        return web.json_response({"bouquets": [["bouquet:", "TV"]]})

    async def services(_request):
        return web.json_response({"services": [{"servicereference": "service:", "servicename": "Station"}]})

    async def create(request):
        assert request.query["disabled"] == "1"
        receiver_timers.append({
            **MANUAL, "serviceref": request.query["sRef"], "name": request.query["name"],
            "begin": int(request.query["begin"]), "end": int(request.query["end"]),
        })
        return web.json_response({"result": True, "message": "Created"})

    async def toggle(request):
        assert int(request.query["begin"]) == receiver_timers[0]["begin"]
        receiver_timers[0].update(disabled=0, state=0)
        return web.json_response({"result": True, "message": "Enabled"})

    async def delete(request):
        assert int(request.query["end"]) == receiver_timers[0]["end"]
        receiver_timers.clear()
        return web.json_response({"result": True, "message": "Deleted"})

    app = web.Application()
    for path, handler in (
        ("/api/timerlist", timers), ("/api/movielist", movies), ("/api/bouquets", bouquets),
        ("/api/getservices", services), ("/api/timeradd", create),
        ("/api/timertogglestatus", toggle), ("/api/timerdelete", delete),
    ):
        app.router.add_get(path, handler)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={"enable_timer_management": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    ws = await hass_ws_client()
    await ws.send_json_auto_id({
        "type": f"{DOMAIN}/timer/manual_create", "entry_id": entry.entry_id,
        "bouquet": "bouquet:", "sref": "service:", "name": "Manual",
        "begin": "2100-01-01T00:00", "end": "2100-01-01T01:00", "confirm": True,
    })
    assert (await ws.receive_json())["result"]["outcome"] == "created_disabled"
    await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
    token = (await ws.receive_json())["result"]["timers"][0]["action_token"]
    action = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
              "action": "toggle", "token": token, "confirm": True}
    await ws.send_json_auto_id(action.copy())
    assert (await ws.receive_json())["result"]["outcome"] == "toggled"
    await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
    token = (await ws.receive_json())["result"]["timers"][0]["action_token"]
    await ws.send_json_auto_id({**action, "token": token, "action": "delete"})
    assert (await ws.receive_json())["result"]["outcome"] == "deleted"
    assert receiver_timers == []
    assert await hass.config_entries.async_unload(entry.entry_id)
