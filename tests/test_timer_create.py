"""Tests for guarded EPG timer creation through Home Assistant."""

import asyncio
import time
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
    **MANUAL, "eit": 0, "description": "Test description", "tags": "",
    "dirname": "None", "afterevent": 3, "vpsplugin_enabled": False,
    "vpsplugin_overwrite": False, "vpsplugin_time": -1, "autoadjust": 0,
    "always_zap": -1, "dontsave": 0, "allow_duplicate": 1, "asrefs": "",
    "filename": None, "descriptionextended": "", "duration": 3600,
    "realbegin": "01.01.2100 00:00", "realend": "01.01.2100 01:00",
    "startprepare": 4102444770, "nextactivation": None, "firsttryprepare": False,
    "backoff": 0, "logentries": [], "toggledisabled": 0, "toggledisabledimg": "",
}
FULL_EDITABLE = {
    **EDITABLE,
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
@pytest.mark.enable_socket
@pytest.mark.parametrize(("repeated", "disabled", "vps"), [(1, 1, False), (1, 0, False), (5, 1, False), (0, 1, True)])
async def test_verified_extended_rename_through_receiver_stub(hass, hass_ws_client, aiohttp_server, repeated, disabled, vps):
    """Expose verified rename profiles and preserve recurrence and VPS over HTTP."""
    timer = {**FULL_EDITABLE, "repeated": repeated, "disabled": disabled, "state": 3 if disabled else 0,
             "vpsplugin_enabled": vps, "vpsplugin_overwrite": vps}
    writes = []

    async def timers(_request):
        return web.json_response({"timers": [timer]})

    async def movies(_request):
        return web.json_response({"movies": []})

    async def change(request):
        writes.append(dict(request.query))
        timer["name"] = request.query["name"]
        return web.json_response({"result": True, "message": "OK"})

    app = web.Application()
    app.router.add_get("/api/timerlist", timers)
    app.router.add_get("/api/movielist", movies)
    app.router.add_get("/api/timerchange", change)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    ws = await hass_ws_client()
    await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
    item = (await ws.receive_json())["result"]["timers"][0]
    token = item["edit_token"]
    assert item["reschedule_allowed"] is False
    await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id,
                                "token": token, "begin": "2100-01-01T00:01",
                                "end": "2100-01-01T01:01", "confirm": True})
    assert (await ws.receive_json())["error"]["code"] == "timer_unavailable"
    await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                                "token": token, "name": "Renamed", "confirm": True})
    assert (await ws.receive_json())["result"]["outcome"] == "renamed"
    assert len(writes) == 1
    assert writes[0]["repeated"] == str(repeated)
    assert writes[0]["vpsplugin_enabled"] == str(int(vps))
    assert writes[0]["vpsplugin_overwrite"] == str(int(vps))
    assert writes[0]["disabled"] == str(disabled)
    assert timer["repeated"] == repeated
    assert timer["vpsplugin_enabled"] is vps
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(("repeated", "disabled", "vps"), [(1, 1, False), (1, 0, False), (5, 1, False), (0, 1, True)])
async def test_extended_profile_one_minute_shift(hass, hass_ws_client, hass_read_only_access_token, repeated, disabled, vps):
    """Allow only the observed one-minute forward shift, preserving the profile."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    timer = {**FULL_EDITABLE, "begin": 4102747200, "end": 4102750800,
             "realbegin": "04.01.2100 12:00", "realend": "04.01.2100 13:00", "startprepare": 4102747170,
             "repeated": repeated, "disabled": disabled, "state": 3 if disabled else 0,
             "vpsplugin_enabled": vps, "vpsplugin_overwrite": vps, "logentries": [["old"]]}

    async def shift(identity, begin, end):
        assert identity["repeated"] == repeated
        assert identity["vpsplugin_enabled"] is vps
        timer.update(begin=begin, end=end, realbegin="04.01.2100 12:01", realend="04.01.2100 13:01",
                     startprepare=4102747230, logentries=[["old"], ["new"]])

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: (timer,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer", side_effect=shift) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        item = (await ws.receive_json())["result"]["timers"][0]
        assert item["reschedule_allowed"] is False
        assert item["shift_minute_allowed"] is True
        request = {"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id,
                   "token": item["edit_token"], "begin": "2100-01-04T12:02", "end": "2100-01-04T13:02", "confirm": True}
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        await readonly.send_json_auto_id(request.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        hass.config_entries.async_update_entry(entry, options={"enable_timer_edit": True})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_unavailable"
        hass.config_entries.async_update_entry(entry, options={"enable_timer_edit": True, "enable_timer_reschedule": True})
        for bad_begin, bad_end in (
            ("2100-01-04T12:02", "2100-01-04T13:02"),
            ("2100-01-04T12:01", "2100-01-04T13:00"),
            ("2100-01-04T11:59", "2100-01-04T12:59"),
        ):
            await ws.send_json_auto_id({**request, "begin": bad_begin, "end": bad_end})
            assert (await ws.receive_json())["error"]["code"] == "timer_unavailable"
        write.assert_not_awaited()
        await ws.send_json_auto_id({**request, "begin": "2100-01-04T12:01", "end": "2100-01-04T13:01"})
        assert (await ws.receive_json())["result"]["outcome"] == "rescheduled"
        write.assert_awaited_once()
        assert timer["repeated"] == repeated and timer["vpsplugin_enabled"] is vps
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["timeout", "prepare", "display", "nextactivation", "metadata", "log"])
async def test_extended_shift_uncertainty_blocks_service(hass, hass_ws_client, failure):
    """Keep both identities and the service blocked if the shift cannot be verified."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    timer = {**FULL_EDITABLE, "begin": 4102747200, "end": 4102750800,
             "realbegin": "04.01.2100 12:00", "realend": "04.01.2100 13:00", "startprepare": 4102747170,
             "repeated": 1, "logentries": [["old"]]}

    async def shift(_identity, begin, end):
        if failure == "timeout":
            raise ConnectionError("timeout")
        timer.update(begin=begin, end=end, realbegin="04.01.2100 12:01", realend="04.01.2100 13:01",
                     startprepare=4102747230)
        if failure == "prepare":
            timer["startprepare"] += 1
        elif failure == "display":
            timer["realbegin"] = "04.01.2100 12:02"
        elif failure == "nextactivation":
            timer["nextactivation"] = 42
        elif failure == "metadata":
            timer["descriptionextended"] = "Unexpected"
        else:
            timer["logentries"] = []

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: (timer,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer", side_effect=shift) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        request = {"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id, "token": token,
                   "begin": "2100-01-04T12:01", "end": "2100-01-04T13:01", "confirm": True}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        coordinator = hass.data[DOMAIN][entry.entry_id]
        assert coordinator.uncertain_recurring_services == {"service"}
        assert {("service", 4102747200, 4102750800), ("service", 4102747260, 4102750860)} <= coordinator.uncertain_timer_operations
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] in ("timer_uncertain", "timer_changed")
        await ws.send_json_auto_id(listing.copy())
        assert "edit_token" not in (await ws.receive_json())["result"]["timers"][0]
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("blocker", ["same_service", "uncertain_operation", "uncertain_creation", "snapshot"])
async def test_extended_shift_refuses_conflicts_before_write(hass, hass_ws_client, blocker):
    """Never rely on the receiver to reject conflicts or a stale timer snapshot."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    timer = {**FULL_EDITABLE, "begin": 4102747200, "end": 4102750800,
             "realbegin": "04.01.2100 12:00", "realend": "04.01.2100 13:00", "startprepare": 4102747170,
             "repeated": 1}
    timers = [timer]
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData(tuple(timers), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer", new_callable=AsyncMock) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        coordinator = hass.data[DOMAIN][entry.entry_id]
        if blocker == "same_service":
            timers.append({**MANUAL, "begin": timer["begin"] + 7200, "end": timer["end"] + 7200})
        elif blocker == "uncertain_operation":
            coordinator.uncertain_timer_operations.add(("service", timer["begin"] + 7200, timer["end"] + 7200))
        elif blocker == "uncertain_creation":
            coordinator.uncertain_timer_creations.add(("service", 42))
        else:
            timer["descriptionextended"] = "Changed elsewhere"
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id,
                                    "token": token, "begin": "2100-01-04T12:01",
                                    "end": "2100-01-04T13:01", "confirm": True})
        assert (await ws.receive_json())["error"]["code"] == {
            "same_service": "timer_exists", "uncertain_operation": "timer_uncertain",
            "uncertain_creation": "timer_uncertain", "snapshot": "timer_changed",
        }[blocker]
        write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(("begin", "end", "zone", "repeated", "display_begin", "display_end", "allowed"), [
    ("2100-01-04T12:00", "2100-01-04T13:00", "UTC", 1, "04.01.2100 12:00", "04.01.2100 13:00", True),
    ("2100-01-04T12:00", "2100-01-04T13:00", "UTC", 1, "04.01.2100 13:00", "04.01.2100 14:00", False),
    ("2100-01-05T12:00", "2100-01-05T13:00", "UTC", 1, "05.01.2100 12:00", "05.01.2100 13:00", False),
    ("2100-01-04T23:59", "2100-01-05T00:30", "UTC", 1, "04.01.2100 23:59", "05.01.2100 00:30", False),
    ("2030-03-31T01:59", "2030-03-31T03:30", "Europe/Berlin", 0, "31.03.2030 01:59", "31.03.2030 03:30", False),
    ("2030-10-27T02:30", "2030-10-27T04:00", "Europe/Berlin", 0, "27.10.2030 02:30", "27.10.2030 04:00", False),
])
def test_extended_shift_rejects_unverified_local_times(begin, end, zone, repeated, display_begin, display_end, allowed):
    """Require matching receiver display times and reject DST and date boundaries."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from custom_components.vuplus_manager.timers import editable_timer, verified_minute_shift

    local_zone = ZoneInfo(zone)
    start = int(datetime.fromisoformat(begin).replace(tzinfo=local_zone).timestamp())
    finish = int(datetime.fromisoformat(end).replace(tzinfo=local_zone).timestamp())
    timer = {**FULL_EDITABLE, "begin": start, "end": finish, "duration": finish - start,
             "realbegin": display_begin, "realend": display_end, "repeated": repeated,
             "vpsplugin_enabled": repeated == 0, "vpsplugin_overwrite": repeated == 0}
    identity = editable_timer(timer, 0)
    assert identity is not None
    assert verified_minute_shift(timer, identity, local_zone) is allowed


@pytest.mark.parametrize(("before_next", "after_next", "allowed"), [
    (None, None, True), (100, 100, True), (100, 160, True),
    (None, 100, False), (100, None, False), (100, 101, False), (100, True, False),
])
def test_extended_shift_verifies_next_activation(before_next, after_next, allowed):
    """Only accept the next-activation behavior observed in the isolated probes."""
    from zoneinfo import ZoneInfo

    from custom_components.vuplus_manager.websocket_api import _minute_shift_preserves_derived

    before = {"startprepare": 4102747170, "nextactivation": before_next}
    after = {"startprepare": 4102747230, "nextactivation": after_next,
             "realbegin": "04.01.2100 12:01", "realend": "04.01.2100 13:01"}
    assert _minute_shift_preserves_derived(before, after, 4102747260, 4102750860, ZoneInfo("UTC")) is allowed


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [
    {"repeated": 2}, {"repeated": 5, "disabled": 0, "state": 0},
    {"repeated": 1, "vpsplugin_enabled": True, "vpsplugin_overwrite": True},
    {"vpsplugin_enabled": True, "vpsplugin_overwrite": True, "disabled": 0, "state": 0},
    {"repeated": 1, "new_unverified_field": True},
    {"repeated": 1, "logentries": None},
    {"repeated": 1, "duration": 1},
])
async def test_unverified_extended_profiles_remain_unavailable(hass, hass_ws_client, change):
    """Do not extend rename to profiles or fields without receiver evidence."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               return_value=ReceiverData(({**FULL_EDITABLE, **change},), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        assert "edit_token" not in (await ws.receive_json())["result"]["timers"][0]
        assert await hass.config_entries.async_unload(entry.entry_id)


def test_extended_profile_requires_complete_observed_fields():
    """Missing observed receiver fields prevent the expanded edit profile."""
    from custom_components.vuplus_manager.timers import editable_timer

    timer = {**FULL_EDITABLE, "repeated": 1}
    for field in timer:
        incomplete = {key: value for key, value in timer.items() if key != field}
        assert editable_timer(incomplete, 0) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["field", "log_replaced", "log_appended"])
async def test_extended_rename_rechecks_snapshot_and_append_only_logs(hass, hass_ws_client, change):
    """Reject concurrent field or log changes, but allow appended receiver logs."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    timer = {**FULL_EDITABLE, "repeated": 1, "logentries": [["original"]]}

    async def snapshot():
        return ReceiverData((timer,), ())

    async def rename(_identity, name):
        timer["name"] = name
        timer["logentries"].append(["rename"])

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: (timer,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", side_effect=rename) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        if change == "field":
            timer["descriptionextended"] = "Changed elsewhere"
        elif change == "log_replaced":
            timer["logentries"] = [["changed"]]
        else:
            timer["logentries"] = [["original"], ["new"]]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                                    "token": token, "name": "Renamed", "confirm": True})
        result = await ws.receive_json()
        if change == "log_appended":
            assert result["result"]["outcome"] == "renamed"
            write.assert_awaited_once()
        else:
            assert result["error"]["code"] == "timer_changed"
            write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["rename", "reschedule"])
@pytest.mark.parametrize("change", ["field", "added", "removed", "nested", "log_replaced", "log_appended"])
async def test_default_edit_rechecks_complete_snapshot(hass, hass_ws_client, operation, change):
    """Reject concurrent changes to standard timers except append-only logs."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    timer = {**FULL_EDITABLE, "logentries": [["original"]]}

    async def rename(_identity, name):
        timer["name"] = name

    async def reschedule(_identity, begin, end):
        timer.update(
            begin=begin, end=end, duration=end - begin,
            realbegin="01.01.2100 00:01", realend="01.01.2100 01:01",
            startprepare=4102444830,
        )

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: (timer,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", side_effect=rename) as rename_write,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer", side_effect=reschedule) as time_write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        if change == "field":
            timer["descriptionextended"] = "Changed elsewhere"
        elif change == "added":
            timer["new_field"] = True
        elif change == "removed":
            del timer["descriptionextended"]
        elif change == "nested":
            timer["logentries"][0][0] = "changed"
        elif change == "log_replaced":
            timer["logentries"] = [["changed"]]
        else:
            timer["logentries"] = [["original"], ["new"]]
        request = {"type": f"{DOMAIN}/timer/{operation}", "entry_id": entry.entry_id, "token": token, "confirm": True}
        if operation == "rename":
            request["name"] = "Renamed"
        else:
            request.update(begin="2100-01-01T00:01", end="2100-01-01T01:01")
        await ws.send_json_auto_id(request)
        result = await ws.receive_json()
        write = rename_write if operation == "rename" else time_write
        if change == "log_appended":
            assert result["result"]["outcome"] == ("renamed" if operation == "rename" else "rescheduled")
            write.assert_awaited_once()
        else:
            assert result["error"]["code"] == "timer_changed"
            write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(("added", "expected"), [(1, True), (256, True), (257, False)])
def test_default_edit_token_bounds_appended_log_search(added, expected):
    """Keep long existing logs usable while bounding the number of appended entries checked."""
    from types import SimpleNamespace

    from custom_components.vuplus_manager.timers import editable_timer
    from custom_components.vuplus_manager.websocket_api import _edit_token_matches, _timer_action_token

    coordinator = SimpleNamespace(timer_action_secret=b"test secret")
    timer = {**EDITABLE, "logentries": [["old"]] * 300}
    identity = editable_timer(timer, 0)
    assert identity is not None
    token = _timer_action_token(coordinator, identity)
    timer["logentries"] = timer["logentries"] + [["new"]] * added
    current = editable_timer(timer, 0)
    assert current is not None
    assert _edit_token_matches(coordinator, timer, current, 0, token) is expected


@pytest.mark.asyncio
async def test_extended_rename_requires_admin_and_opt_in(hass, hass_ws_client, hass_read_only_access_token):
    """Keep the original authorization and option gates for recurring profiles."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    timer = {**FULL_EDITABLE, "repeated": 1, "descriptionextended": "Previously observed description"}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              return_value=ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", return_value=(timer,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", new_callable=AsyncMock) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        await readonly.send_json_auto_id(listing.copy())
        assert "edit_token" not in (await readonly.receive_json())["result"]["timers"][0]
        request = {"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                   "token": token, "name": "Renamed", "confirm": True}
        await readonly.send_json_auto_id(request.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        hass.config_entries.async_update_entry(entry, options={"enable_timer_edit": False})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_unavailable"
        write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["timeout", "unexpected_change", "log_truncated"])
async def test_recurring_rename_uncertainty_blocks_service_writes(hass, hass_ws_client, failure):
    """An unconfirmed recurring edit blocks a retry and other writes on its service."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_management": True})
    entry.add_to_hass(hass)
    timers = [{**FULL_EDITABLE, "repeated": 1, "logentries": [["original"]]}, {**MANUAL, "begin": MANUAL["begin"] + 7200,
                                                  "end": MANUAL["end"] + 7200}]

    async def snapshot():
        return ReceiverData(tuple(timers), ())

    async def rename(_identity, name):
        if failure == "timeout":
            raise ConnectionError("timeout")
        timers[0]["name"] = name
        if failure == "unexpected_change":
            timers[0]["descriptionextended"] = "Unexpected"
        else:
            timers[0]["logentries"] = []

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", side_effect=rename) as write,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state", new_callable=AsyncMock) as manage,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        items = (await ws.receive_json())["result"]["timers"]
        rename_request = {"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                          "token": items[0]["edit_token"], "name": "Renamed", "confirm": True}
        manage_request = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                          "token": items[1]["action_token"], "action": "toggle", "confirm": True}
        await ws.send_json_auto_id({**rename_request, "name": "Renamed Ä"})
        assert (await ws.receive_json())["error"]["code"] == "invalid_name"
        write.assert_not_awaited()
        await ws.send_json_auto_id(rename_request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(rename_request.copy())
        assert (await ws.receive_json())["error"]["code"] in ("timer_uncertain", "timer_changed")
        await ws.send_json_auto_id(manage_request)
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(listing.copy())
        items = (await ws.receive_json())["result"]["timers"]
        assert "edit_token" not in items[0]
        assert items[0]["edit_unavailable_reason"] == "uncertain"
        assert "action_token" not in items[1]
        write.assert_awaited_once()
        manage.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("uncertainty", ["operation", "creation"])
async def test_recurring_rename_blocks_existing_service_uncertainty(hass, hass_ws_client, uncertainty):
    """A previous uncertain write anywhere on the service blocks recurring edits."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    timer = {**FULL_EDITABLE, "repeated": 1}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              return_value=ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", return_value=(timer,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", new_callable=AsyncMock) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        coordinator = hass.data[DOMAIN][entry.entry_id]
        if uncertainty == "operation":
            coordinator.uncertain_timer_operations.add(("service", timer["begin"] + 7200, timer["end"] + 7200))
        else:
            coordinator.uncertain_timer_creations.add(("service", 42))
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                                    "token": token, "name": "Renamed", "confirm": True})
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(listing.copy())
        assert "edit_token" not in (await ws.receive_json())["result"]["timers"][0]
        write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(("disabled", "state"), [(0, 0), (1, 3)])
async def test_rename_is_opt_in_and_preserves_receiver_fields(hass, hass_ws_client, hass_read_only_access_token, hass_standard_access_token, disabled, state):
    """Allow control users to rename only verified timers with explicit opt-in."""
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
        ws = await hass_ws_client(access_token=hass_standard_access_token)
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
async def test_reschedule_timer_checks_and_verifies_times(hass, hass_ws_client, hass_read_only_access_token, hass_standard_access_token, disabled, state, name):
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
        timers[0].update(
            begin=begin, end=end, realbegin="01.01.2100 00:01",
            realend="01.01.2100 01:01", startprepare=identity["begin"] - 30 + 60,
        )
        return "OK"

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_reschedule_timer", side_effect=reschedule, create=True) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client(access_token=hass_standard_access_token)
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
        await ws.send_json_auto_id({**request, "begin": "2100-01-01T00:02", "end": "2100-01-01T01:02"})
        assert (await ws.receive_json())["error"]["code"] == "timer_unavailable"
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
        timers[0].update(
            begin=begin, end=end, realbegin="01.01.2100 00:01",
            realend="01.01.2100 01:01", startprepare=identity["begin"] + 30,
            description="Unexpected",
        )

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
@pytest.mark.parametrize(("timer", "editable"), [
    ({**FULL_EDITABLE, "eit": 42, "disabled": 0, "state": 0}, True),
    ({**FULL_EDITABLE, "eit": 42}, False),
])
async def test_epg_edit_requires_observed_enabled_profile(hass, hass_ws_client, timer, editable):
    """Keep disabled EPG edits unavailable until that profile is verified."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               return_value=ReceiverData((timer,), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        view = (await ws.receive_json())["result"]["timers"][0]
        assert ("edit_token" in view) is editable
        if editable:
            assert view["reschedule_allowed"] is False
            assert view["reschedule_unavailable_reason"] == "one_minute_only"
            assert view["shift_minute_allowed"] is True
        else:
            assert view["edit_unavailable_reason"] == "unverified_profile"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(("change", "reason"), [
    ({"state": 2, "disabled": 0}, "running"),
    ({"repeated": 2}, "recurrence"),
    ({"tags": "non-default"}, "unverified_profile"),
])
async def test_unverified_edit_profiles_explain_unavailability(hass, hass_ws_client, change, reason):
    """Expose a concise explanation instead of silently hiding unsupported edits."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               return_value=ReceiverData(({**FULL_EDITABLE, **change},), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        view = (await ws.receive_json())["result"]["timers"][0]
        assert "edit_token" not in view
        assert view["edit_unavailable_reason"] == reason
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [
    "extended", "nested", "removed", "added", "log_truncated",
    "bad_duration", "bad_derived_type", "derived",
])
async def test_reschedule_reconciles_non_timing_fields(hass, hass_ws_client, change):
    """Detect unrelated changes while permitting timing metadata and appended logs."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True, "enable_timer_reschedule": True})
    entry.add_to_hass(hass)
    timers = [{**EDITABLE, "logentries": [["old"]]}]

    async def reschedule(_identity, begin, end):
        timers[0].update(begin=begin, end=end, realbegin="01.01.2100 00:01",
                         realend="01.01.2100 01:01", startprepare=4102444830,
                         duration=end - begin)
        if change == "extended":
            timers[0]["descriptionextended"] = "Unexpected"
        elif change == "nested":
            timers[0]["logentries"][0][0] = "changed"
        elif change == "removed":
            del timers[0]["descriptionextended"]
        elif change == "added":
            timers[0]["new_field"] = True
        elif change == "log_truncated":
            timers[0]["logentries"].clear()
        elif change == "bad_duration":
            timers[0]["duration"] = 1
        elif change == "bad_derived_type":
            timers[0]["realbegin"] = None
        else:
            timers[0]["logentries"].append(["new"])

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
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/reschedule", "entry_id": entry.entry_id,
                                    "token": token, "begin": "2100-01-01T00:01",
                                    "end": "2100-01-01T01:01", "confirm": True})
        response = await ws.receive_json()
        if change == "derived":
            assert response["result"]["outcome"] == "rescheduled"
        else:
            assert response["error"]["code"] == "timer_uncertain"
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
    ({"duration": 12}, "2100-01-01T00:01", "2100-01-01T01:01", "timer_changed"),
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
        timer_view = (await ws.receive_json())["result"]["timers"][0]
        token = timer_view.get("edit_token")
        if token is None:
            assert expected == "timer_changed"
            write.assert_not_awaited()
            assert await hass.config_entries.async_unload(entry.entry_id)
            return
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
@pytest.mark.parametrize("change", ["extended", "nested", "type_changed", "removed", "added", "log_truncated", "log_appended"])
async def test_rename_reconciles_all_returned_fields(hass, hass_ws_client, change):
    """Detect unrelated receiver changes while allowing append-only timer logs."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_edit": True})
    entry.add_to_hass(hass)
    timers = [{**EDITABLE, "logentries": [["old"]]}]

    async def rename(_identity, name):
        timers[0]["name"] = name
        if change == "extended":
            timers[0]["descriptionextended"] = "Unexpected"
        elif change == "nested":
            timers[0]["logentries"][0][0] = "changed"
        elif change == "type_changed":
            timers[0]["descriptionextended"] = True
        elif change == "removed":
            del timers[0]["descriptionextended"]
        elif change == "added":
            timers[0]["new_field"] = True
        elif change == "log_truncated":
            timers[0]["logentries"].clear()
        else:
            timers[0]["logentries"].append(["new"])

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData(tuple(timers), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_rename_timer", side_effect=rename) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["edit_token"]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timer/rename", "entry_id": entry.entry_id,
                                    "token": token, "name": "Renamed", "confirm": True})
        response = await ws.receive_json()
        if change == "log_appended":
            assert response["result"]["outcome"] == "renamed"
        else:
            assert response["error"]["code"] == "timer_uncertain"
            await ws.send_json_auto_id(listing.copy())
            assert "edit_token" not in (await ws.receive_json())["result"]["timers"][0]
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("change", [
    {"disabled": 0, "state": 2}, {"disabled": 1, "state": 0}, {"tags": "tag"}, {"dirname": "/custom"},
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
@pytest.mark.parametrize(
    ("timers", "expected"),
    [
        (({**MANUAL, "eit": 99, "disabled": 0, "state": 0},), True),
        (({**MANUAL, "eit": 0, "disabled": 0, "state": 0},), True),
        (({**MANUAL, "eit": 99, "disabled": 0, "state": 0},
          {**MANUAL, "eit": 100, "begin": MANUAL["end"] - 300, "end": MANUAL["end"] + 1800,
           "disabled": 0, "state": 0}), True),
        (({**MANUAL, "eit": 99, "begin": MANUAL["begin"] + 1, "disabled": 0, "state": 0},), False),
        (({**MANUAL, "eit": 99, "disabled": 0, "state": 0},
          {**MANUAL, "eit": 100, "begin": MANUAL["begin"] - 60, "disabled": 0, "state": 0}), False),
        (({**MANUAL, "eit": 99, "repeated": 1, "disabled": 0, "state": 0},), False),
        (({**MANUAL, "eit": 99, "disabled": 0, "state": 0},
          {"serviceref": "service:", "eit": None, "disabled": 0}), False),
    ],
)
async def test_epg_search_time_covered_timer_delete_is_unique(hass, hass_ws_client, timers, expected):
    """Offer the concrete timer only for a unique, complete and eligible time match."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData(timers, ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
              new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/epg/search", "entry_id": entry.entry_id, "query": "Test"})
        event = (await ws.receive_json())["result"]["events"][0]
        assert ("timer_delete_token" in event) is expected
        assert ("timer_delete_details" in event) is expected
        if expected:
            assert event["timer_delete_details"] == {
                "name": timers[0]["name"], "begin": timers[0]["begin"], "end": timers[0]["end"],
            }
            await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
            assert event["timer_delete_token"] == (await ws.receive_json())["result"]["timers"][0]["delete_token"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_current_program_delete_details_require_fresh_authorized_unique_tv_timer(
    hass, hass_ws_client, hass_read_only_access_token,
):
    """Expose the same guarded deletion identity in timeline events as in search."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={"enable_timer_management": True, "include_radio": True},
    )
    entry.add_to_hass(hass)
    timer = {**MANUAL, "eit": 42, "disabled": 0, "state": 0}
    now = EVENT["begin_timestamp"] - 3600

    async def window(_bouquet, start):
        return (EVENT,) if EVENT["begin_timestamp"] < start + 7200 and EVENT["begin_timestamp"] + EVENT["duration_sec"] > start else ()

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "Station"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", side_effect=window),
        patch("custom_components.vuplus_manager.websocket_api.dt_util") as clock,
    ):
        clock.utcnow.return_value.timestamp.return_value = now
        assert await hass.config_entries.async_setup(entry.entry_id)
        admin = await hass_ws_client()
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/epg/current", "entry_id": entry.entry_id,
                   "kind": "tv", "bouquet": "bouquet:", "day_offset": 0}

        async def event_for(ws, message):
            await ws.send_json_auto_id(message.copy())
            response = await ws.receive_json()
            assert response["success"]
            return response["result"]["programs"][0]["events"][0]

        event = await event_for(admin, request)
        assert len(event["timer_delete_token"]) == 64
        assert event["timer_delete_details"] == {"name": timer["name"], "begin": timer["begin"], "end": timer["end"]}
        assert "timer_delete_token" not in await event_for(readonly, request)
        assert "timer_delete_token" not in await event_for(admin, {**request, "kind": "radio"})
        coordinator = hass.data[DOMAIN][entry.entry_id]
        for timers in ((timer, timer), ({**timer, "repeated": 1},), ({**timer, "state": 2},)):
            coordinator.data = ReceiverData(timers, ())
            assert "timer_delete_token" not in await event_for(admin, request)
        coordinator.data = ReceiverData((timer,), ())
        coordinator.last_update_success = False
        assert "timer_delete_token" not in await event_for(admin, request)
        coordinator.last_update_success = True
        hass.config_entries.async_update_entry(entry, options={"enable_timer_management": False, "include_radio": True})
        assert "timer_delete_token" not in await event_for(admin, request)
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_delete_rechecks_association_against_current_receiver_timers(hass, hass_ws_client):
    """Reject an association that becomes ambiguous before the confirmed deletion."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timer = {**MANUAL, "eit": 99, "disabled": 0, "state": 0}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
              new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/epg/search", "entry_id": entry.entry_id, "query": "Test"})
        event = (await ws.receive_json())["result"]["events"][0]
        request = {
            "type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id, "action": "delete",
            "token": event["timer_delete_token"], "confirm": True,
            "epg_event": {key: event[key] for key in ("sref", "id", "begin_timestamp", "end_timestamp")},
        }
        coordinator = hass.data[DOMAIN][entry.entry_id]
        other = {**timer, "eit": 100, "begin": timer["begin"] - 60}

        async def refresh():
            coordinator.data = ReceiverData((), ())

        with (
            patch.object(coordinator.client, "async_get_timers", new_callable=AsyncMock,
                         return_value=(timer, other)) as get_timers,
            patch.object(coordinator.client, "async_change_timer_state", new_callable=AsyncMock) as change,
            patch.object(coordinator, "async_refresh", side_effect=refresh),
        ):
            await ws.send_json_auto_id(request.copy())
            assert (await ws.receive_json())["error"]["code"] == "timer_changed"
            change.assert_not_awaited()
            get_timers.return_value = (timer,)
            await ws.send_json_auto_id(request.copy())
            assert (await ws.receive_json())["result"]["outcome"] == "deleted"
            change.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_search_delete_token_is_guarded_and_unambiguous(hass, hass_ws_client, hass_read_only_access_token):
    """Search offers deletion only for a unique eligible timer and authorized user."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timer = {**MANUAL, "eit": 42, "disabled": 0, "state": 0}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
              new_callable=AsyncMock, return_value=(EVENT,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/epg/search", "entry_id": entry.entry_id, "query": "Test"}
        await ws.send_json_auto_id(request.copy())
        event = (await ws.receive_json())["result"]["events"][0]
        assert len(event["timer_delete_token"]) == 64
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        assert event["timer_delete_token"] == (await ws.receive_json())["result"]["timers"][0]["delete_token"]
        await readonly.send_json_auto_id(request.copy())
        readonly_event = (await readonly.receive_json())["result"]["events"][0]
        assert "timer_delete_token" not in readonly_event
        assert "timer_delete_details" not in readonly_event
        coordinator = hass.data[DOMAIN][entry.entry_id]
        coordinator.data = ReceiverData(({**timer, "disabled": 1, "state": 3},), ())
        await ws.send_json_auto_id(request.copy())
        assert "timer_delete_token" in (await ws.receive_json())["result"]["events"][0]
        hass.config_entries.async_update_entry(entry, options={"enable_timer_management": False})
        await ws.send_json_auto_id(request.copy())
        assert "timer_delete_token" not in (await ws.receive_json())["result"]["events"][0]
        hass.config_entries.async_update_entry(entry, options={"enable_timer_management": True})
        for timers in (
            (timer, timer), ({**timer, "repeated": 1},),
            ({**timer, "eit": 0, "begin": timer["begin"] + 1},), ({**timer, "state": 2},),
            (timer, {"serviceref": "service:", "eit": None, "disabled": 0}),
        ):
            coordinator.data = ReceiverData(timers, ())
            await ws.send_json_auto_id(request.copy())
            assert "timer_delete_token" not in (await ws.receive_json())["result"]["events"][0]
        coordinator.data = ReceiverData((timer,), ())
        coordinator.uncertain_timer_operations.add(("service", timer["begin"] + 30, timer["end"] + 30))
        await ws.send_json_auto_id(request.copy())
        assert "timer_delete_token" not in (await ws.receive_json())["result"]["events"][0]
        coordinator.uncertain_timer_operations.clear()
        coordinator.data = ReceiverData(({**timer, "eit": 99},), ())
        coordinator.uncertain_timer_creations.add(("service", 99))
        await ws.send_json_auto_id(request.copy())
        assert "timer_delete_token" not in (await ws.receive_json())["result"]["events"][0]
        coordinator.uncertain_timer_creations.clear()
        coordinator.last_update_success = False
        await ws.send_json_auto_id(request.copy())
        assert "timer_delete_token" not in (await ws.receive_json())["result"]["events"][0]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_timer_toggle_and_delete_are_guarded(hass, hass_ws_client, hass_read_only_access_token):
    """Allow verified toggle and deletion of a uniquely identified EPG timer."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timers = [{**MANUAL, "eit": 42, "disabled": 0, "state": 0, "description": "Preserve this"}]

    async def snapshot():
        return ReceiverData(tuple(timer.copy() for timer in timers), ())

    async def change(action, _service, _begin, _end):
        if action == "delete":
            timers.clear()
        else:
            timers[0].update(disabled=1, state=3)

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", side_effect=snapshot),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              side_effect=lambda: tuple(timer.copy() for timer in timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state", side_effect=change) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        user_ws = await hass_ws_client(access_token=hass_read_only_access_token)
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await user_ws.send_json_auto_id(listing.copy())
        assert not ({"action_token", "delete_token"} & (await user_ws.receive_json())["result"]["timers"][0].keys())
        await ws.send_json_auto_id(listing.copy())
        timer = (await ws.receive_json())["result"]["timers"][0]
        toggle_token = timer["action_token"]
        delete_token = timer["delete_token"]
        assert "service:" not in str(timer)
        request = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                   "action": "delete", "token": delete_token, "confirm": True}
        await user_ws.send_json_auto_id(request.copy())
        assert not (await user_ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "action": "toggle"})
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["description"] = "Changed after listing"
        await ws.send_json_auto_id({**request, "action": "toggle", "token": toggle_token})
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["description"] = "Preserve this"
        timers[0]["eit"] = 43
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers[0]["eit"] = 42
        timers.append(timers[0].copy())
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        timers.pop()
        write.assert_not_awaited()

        await ws.send_json_auto_id({**request, "action": "toggle", "token": toggle_token})
        assert (await ws.receive_json())["result"]["outcome"] == "toggled"
        assert timers[0] == {**MANUAL, "eit": 42, "disabled": 1, "state": 3, "description": "Preserve this"}

        await ws.send_json_auto_id(listing.copy())
        delete_token = (await ws.receive_json())["result"]["timers"][0]["delete_token"]
        request["token"] = delete_token
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "deleted"
        assert write.await_count == 2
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
    """Keep unsupported toggle profiles visibly unavailable and do not offer EPG deletion."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timer = {**MANUAL, "eit": 42, "disabled": 0, "state": 0, **change}
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               new_callable=AsyncMock, return_value=ReceiverData((timer,), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        timer_view = (await ws.receive_json())["result"]["timers"][0]
        assert "delete_token" not in timer_view
        assert "action_token" not in timer_view
        assert timer_view["toggle_unavailable_reason"] == ("recurring" if change.get("repeated") else "unsupported")
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_manual_timer_actions_are_guarded_and_verified(hass, hass_ws_client, hass_read_only_access_token, hass_standard_access_token):
    """Expose opted-in actions to control users and recheck identity before writes."""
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
        ws = await hass_ws_client(access_token=hass_standard_access_token)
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
        token = (await ws.receive_json())["result"]["timers"][0]["delete_token"]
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
@pytest.mark.parametrize("event_id", [0, 42])
async def test_reported_success_without_state_change_is_uncertain(hass, hass_ws_client, event_id):
    """A positive response is not enough to claim a toggle succeeded."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timer = {**MANUAL, "eit": event_id}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((timer,), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              new_callable=AsyncMock, return_value=(timer,)),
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
async def test_toggle_unexpected_field_change_is_uncertain(hass, hass_ws_client):
    """Do not report toggle success if the receiver changes unrelated timer fields."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timer = {**MANUAL, "description": "Original"}

    async def change(*_args):
        timer.update(disabled=0, state=0, description="Unexpected")

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData((timer.copy(),), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              side_effect=lambda: (timer.copy(),)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state",
              side_effect=change) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["timers"][0]["action_token"]
        request = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                   "action": "toggle", "token": token, "confirm": True}
        for expected in ("timer_uncertain", "timer_changed"):
            await ws.send_json_auto_id(request.copy())
            assert (await ws.receive_json())["error"]["code"] == expected
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_toggle_rejection_with_unexpected_field_change_is_uncertain(hass, hass_ws_client):
    """A rejected write is safe to retry only if the complete timer remains unchanged."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    timer = {**MANUAL, "description": "Original"}

    async def change(*_args):
        timer["description"] = "Unexpected"
        raise ApiError("conflict")

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData((timer.copy(),), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              side_effect=lambda: (timer.copy(),)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state",
              side_effect=change) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["timers"][0]["action_token"]
        request = {"type": f"{DOMAIN}/timer/manage", "entry_id": entry.entry_id,
                   "action": "toggle", "token": token, "confirm": True}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_uncertain"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "timer_changed"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("existing_repeat", [0, False, "0"])
@pytest.mark.parametrize("existing_count", [1, 2])
async def test_manual_single_creation_preserves_requested_recurrence(hass, hass_ws_client, existing_repeat, existing_count):
    """A non-overlapping existing timer must not replace the requested repeat mask."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True})
    entry.add_to_hass(hass)
    await hass.config.async_set_time_zone("UTC")
    timers = [{**MANUAL, "begin": MANUAL["begin"] + day * 86400, "end": MANUAL["end"] + day * 86400,
               "repeated": existing_repeat} for day in range(1, existing_count + 1)]

    async def create(service, begin, end, name, repeated=0):
        timers.append({**MANUAL, "serviceref": service, "begin": begin, "end": end,
                       "name": name, "repeated": repeated})

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              side_effect=lambda: ReceiverData(tuple(timers), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              side_effect=lambda: tuple(timers)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_manual_timer",
              side_effect=create) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({
            "type": f"{DOMAIN}/timer/manual_create", "entry_id": entry.entry_id,
            "bouquet": "bouquet:", "sref": "service:", "name": "Manual",
            "begin": "2100-01-01T00:00", "end": "2100-01-01T01:00", "confirm": True,
        })
        assert (await ws.receive_json())["result"]["outcome"] == "created_disabled"
        write.assert_awaited_once_with("service:", MANUAL["begin"], MANUAL["end"], "Manual")
        coordinator = hass.data[DOMAIN][entry.entry_id]
        assert not coordinator.uncertain_timer_operations
        assert not coordinator.uncertain_recurring_services
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_timer_page_only_calculates_visible_actions_but_checks_all_identities(hass, hass_ws_client):
    """Paginate action calculation without overlooking an off-page duplicate."""
    from custom_components.vuplus_manager.timers import actionable_timer, deletable_timer, editable_timer

    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_timer_management": True, "enable_timer_edit": True})
    entry.add_to_hass(hass)
    timers = (
        {**EDITABLE, "name": "First"},
        {**EDITABLE, "name": "Visible", "begin": MANUAL["begin"] + 7200, "end": MANUAL["end"] + 7200},
        {**EDITABLE, "name": "Off-page duplicate", "begin": MANUAL["begin"] + 7200, "end": MANUAL["end"] + 7200},
    )
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              return_value=ReceiverData(timers, ())),
        patch("custom_components.vuplus_manager.websocket_api.actionable_timer", wraps=actionable_timer) as action,
        patch("custom_components.vuplus_manager.websocket_api.deletable_timer", wraps=deletable_timer) as delete,
        patch("custom_components.vuplus_manager.websocket_api.editable_timer", wraps=editable_timer) as edit,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id,
                                    "offset": 1, "limit": 1})
        result = (await ws.receive_json())["result"]
        assert result["total"] == 3 and result["timers"][0]["title"] == "Visible"
        assert not ({"action_token", "delete_token", "edit_token"} & result["timers"][0].keys())
        assert action.call_count == delete.call_count == edit.call_count == 1
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id,
                                    "offset": 0, "limit": 1})
        first = (await ws.receive_json())["result"]["timers"][0]
        assert "delete_token" in first and "edit_token" in first
        assert action.call_count == delete.call_count == edit.call_count == 2
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id,
                                    "offset": 3, "limit": 1})
        assert (await ws.receive_json())["result"]["timers"] == []
        assert action.call_count == delete.call_count == edit.call_count == 2
        timers[2]["begin"] = "invalid"
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id,
                                    "offset": 0, "limit": 1})
        assert (await ws.receive_json())["error"]["code"] == "timers_error"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("event_id", [0, 15142, None, -1])
async def test_manual_create_validates_service_and_verifies_disabled_timer(hass, hass_ws_client, hass_read_only_access_token, hass_standard_access_token, event_id):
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
        ws = await hass_ws_client(access_token=hass_standard_access_token)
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
            timer_view = (await ws.receive_json())["result"]["timers"][0]
            assert "action_token" in timer_view
            assert "delete_token" in timer_view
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
async def test_create_requires_opt_in_and_confirms_fresh_timer(hass, hass_ws_client, hass_standard_access_token):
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
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=({"ref": "tv-bouquet:", "name": "TV"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer",
              new_callable=AsyncMock, return_value="Created") as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client(access_token=hass_standard_access_token)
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
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=({"ref": "tv-bouquet:", "name": "TV"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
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
        assert flow["data_schema"]({}) == {"include_radio": True, "enable_tmdb": False, "remove_tmdb_token": False, "enable_epg_timer_create": False, "enable_timer_management": False, "enable_timer_edit": False, "enable_timer_reschedule": False, "enable_autotimer_management": False, "enable_autotimer_activation": False, "accept_autotimer_vps_risk": False, "enable_recording_delete": False, "enable_recording_stop_delete": False, "enable_recording_stop": False, "enable_instant_recording": False, "enable_recording_playback": False, "enable_receiver_control": False, "enable_receiver_power": False}
        result = await hass.config_entries.options.async_configure(flow["flow_id"], {"include_radio": False, "enable_epg_timer_create": True, "enable_timer_management": False, "enable_timer_edit": True, "enable_timer_reschedule": True, "enable_autotimer_management": True, "enable_autotimer_activation": True, "accept_autotimer_vps_risk": True, "enable_recording_delete": True, "enable_recording_stop_delete": True, "enable_recording_stop": True, "enable_instant_recording": True, "enable_recording_playback": True, "enable_receiver_control": True, "enable_receiver_power": True})
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert entry.options["include_radio"] is False
        assert entry.options["enable_epg_timer_create"] is True
        assert entry.options["enable_timer_edit"] is True
        assert entry.options["enable_timer_reschedule"] is True
        assert entry.options["enable_autotimer_management"] is True
        assert entry.options["enable_autotimer_activation"] is True
        assert entry.options["accept_autotimer_vps_risk"] is True
        assert entry.options["enable_recording_delete"] is True
        assert entry.options["enable_recording_stop_delete"] is True
        assert entry.options["enable_recording_stop"] is True
        assert entry.options["enable_instant_recording"] is True
        assert entry.options["enable_recording_playback"] is True
        assert entry.options["enable_receiver_control"] is True
        assert entry.options["enable_receiver_power"] is True
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        assert flow["data_schema"]({})["include_radio"] is False
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_read_only_and_invalid_requests_never_write(hass, hass_ws_client, hass_read_only_access_token):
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
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=({"ref": "tv-bouquet:", "name": "TV"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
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
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=({"ref": "tv-bouquet:", "name": "TV"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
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
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=({"ref": "tv-bouquet:", "name": "TV"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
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
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
              new_callable=AsyncMock, return_value=({"ref": "tv-bouquet:", "name": "TV"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
              new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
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
@pytest.mark.parametrize("current", [False, True])
async def test_timer_create_through_local_receiver_stub(hass, hass_ws_client, aiohttp_server, current):
    """Create an EPG timer for a future or currently airing event through a local stub."""
    receiver_timers = []
    begin = int(time.time()) - 60 if current else EVENT["begin_timestamp"]
    event = {**EVENT, "begin_timestamp": begin}
    timer = {**TIMER, "begin": begin - 300, "end": begin + 4200}

    async def timer_list(_request):
        return web.json_response({"timers": receiver_timers})

    async def movies(_request):
        return web.json_response({"movies": []})

    async def search(request):
        assert request.query["search"] == "Test"
        return web.json_response({"events": [event]})

    async def bouquets(request):
        assert request.query["stype"] == "tv"
        return web.json_response({"bouquets": [["tv-bouquet:", "TV"]]})

    async def services(request):
        assert request.query["sRef"] == "tv-bouquet:"
        return web.json_response({
            "services": [{"servicereference": "service:", "servicename": "Station"}],
        })

    async def create(request):
        assert request.query["sRef"] == "service:"
        assert request.query["eventid"] == "42"
        receiver_timers.append(timer)
        return web.json_response({"result": True, "message": "Created"})

    app = web.Application()
    app.router.add_get("/api/timerlist", timer_list)
    app.router.add_get("/api/movielist", movies)
    app.router.add_get("/api/epgsearch", search)
    app.router.add_get("/api/bouquets", bouquets)
    app.router.add_get("/api/getservices", services)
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
    request = {**REQUEST, "entry_id": entry.entry_id, "begin_timestamp": begin, "end_timestamp": begin + 3600}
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
    token = (await ws.receive_json())["result"]["timers"][0]["delete_token"]
    await ws.send_json_auto_id({**action, "token": token, "action": "delete"})
    assert (await ws.receive_json())["result"]["outcome"] == "deleted"
    assert receiver_timers == []
    assert await hass.config_entries.async_unload(entry.entry_id)
