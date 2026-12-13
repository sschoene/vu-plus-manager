"""Tests for guarded receiver channel switching."""

import time
from unittest.mock import patch

from aiohttp import web
import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vuplus_manager.client import ConnectionError, ResponseError
from custom_components.vuplus_manager.const import CONF_SCHEME, DOMAIN
from custom_components.vuplus_manager.models import ReceiverData

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def allow_custom_integrations(enable_custom_integrations):
    """Make the custom integration available to Home Assistant tests."""
    return enable_custom_integrations


@pytest.mark.asyncio
@pytest.mark.enable_socket
async def test_instant_recording_through_openwebif_http(hass, hass_ws_client, hass_read_only_access_token, aiohttp_server):
    """Only record a current event on the tuned service and verify the resulting timer."""
    now = int(time.time())
    event = {"id": 42, "sref": "service:", "title": "Live", "begin_timestamp": now - 60, "duration_sec": 3600}
    state = {"service": "other:", "timers": [], "writes": 0}

    async def endpoint(request):
        if request.path == "/api/timerlist":
            return web.json_response({"timers": state["timers"]})
        if request.path == "/api/movielist":
            return web.json_response({"movies": []})
        if request.path == "/api/bouquets":
            return web.json_response({"bouquets": [["bouquet:", "TV"]]})
        if request.path == "/api/getservices":
            return web.json_response({"services": [{"servicereference": "service:", "servicename": "Station"}]})
        if request.path == "/api/epgmulti":
            return web.json_response({"events": [event]})
        if request.path == "/api/powerstate":
            return web.json_response({"result": True, "instandby": False})
        if request.path == "/api/getcurrent":
            return web.json_response({"info": {"result": True, "ref": state["service"]}})
        if request.path == "/api/recordnow":
            state["writes"] += 1
            timer = {"serviceref": state["service"], "begin": int(time.time()), "end": now + 3540,
                     "eit": 42, "state": 2, "justplay": 0, "repeated": 0}
            state["timers"].append(timer)
            return web.json_response({"result": True, "newtimer": timer})
        raise AssertionError(request.path)

    app = web.Application()
    app.router.add_get("/api/{endpoint}", endpoint)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={"enable_instant_recording": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    try:
        ws = await hass_ws_client()
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/receiver/record_now", "entry_id": entry.entry_id,
                   "bouquet": "bouquet:", "sref": "service:", "event_id": 42,
                   "begin_timestamp": now - 60, "end_timestamp": now + 3540, "confirm": True}
        await readonly.send_json_auto_id(request.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert (await ws.receive_json())["error"]["code"] == "confirmation_required"
        hass.config_entries.async_update_entry(entry, options={"enable_receiver_control": True})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "recording_unavailable"
        hass.config_entries.async_update_entry(entry, options={"enable_instant_recording": True})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "recording_wrong_service"
        state["service"] = "service:"
        await ws.send_json_auto_id({**request, "event_id": 43})
        assert (await ws.receive_json())["error"]["code"] == "recording_check_failed"
        await ws.send_json_auto_id({**request, "begin_timestamp": now + 60, "end_timestamp": now + 3660})
        assert (await ws.receive_json())["error"]["code"] == "recording_check_failed"
        assert state["writes"] == 0
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "recording"
        assert state["writes"] == 1
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "recording_exists"
        assert state["writes"] == 1
        state["timers"].clear()
        with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_record_now",
                   return_value={"serviceref": "other:", "begin": now, "end": now + 3540, "eit": 42}) as write:
            await ws.send_json_auto_id(request.copy())
            assert (await ws.receive_json())["error"]["code"] == "recording_uncertain"
            await ws.send_json_auto_id(request.copy())
            assert (await ws.receive_json())["error"]["code"] == "recording_unavailable"
            write.assert_awaited_once()
    finally:
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.enable_socket
async def test_power_control_through_openwebif_http(hass, hass_ws_client, hass_read_only_access_token, aiohttp_server):
    """Confirm and verify each direction, rejecting stale state and unauthorized writes."""
    state = {"standby": True, "writes": []}

    async def endpoint(request):
        if request.path == "/api/timerlist":
            return web.json_response({"timers": []})
        if request.path == "/api/movielist":
            return web.json_response({"movies": []})
        if request.path == "/api/powerstate":
            if "newstate" in request.query:
                command = request.query["newstate"]
                state["writes"].append(command)
                state["standby"] = command == "5"
            return web.json_response({"result": True, "instandby": state["standby"]})
        raise AssertionError(f"Unexpected receiver endpoint: {request.path}")

    app = web.Application()
    app.router.add_get("/api/{endpoint}", endpoint)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={"enable_receiver_power": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    try:
        ws = await hass_ws_client()
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/receiver/power", "entry_id": entry.entry_id,
                   "expected_standby": True, "confirm": True}
        await readonly.send_json_auto_id(request.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert (await ws.receive_json())["error"]["code"] == "confirmation_required"
        await ws.send_json_auto_id({**request, "expected_standby": False})
        assert (await ws.receive_json())["error"]["code"] == "receiver_state_changed"
        assert state["writes"] == []
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["standby"] is False
        await ws.send_json_auto_id({**request, "expected_standby": False})
        assert (await ws.receive_json())["result"]["standby"] is True
        assert state["writes"] == ["4", "5"]
        hass.config_entries.async_update_entry(entry, options={"enable_receiver_control": True})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "receiver_unavailable"
        assert state["writes"] == ["4", "5"]
    finally:
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("write_fails", [False, True])
async def test_uncertain_power_operation_blocks_further_receiver_writes(hass, hass_ws_client, write_fails):
    """Do not retry a power request whose effect cannot be verified."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={"enable_receiver_power": True},
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_standby", return_value=True),
        patch("custom_components.vuplus_manager.websocket_receiver.asyncio.sleep"),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_wake_receiver",
              side_effect=ConnectionError("timeout") if write_fails else None) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/receiver/power", "entry_id": entry.entry_id,
                   "expected_standby": True, "confirm": True}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "receiver_uncertain"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "receiver_unavailable"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.enable_socket
async def test_websocket_switch_through_openwebif_http(hass, hass_ws_client, aiohttp_server):
    """Exercise standby consent and current-only switching across the real HTTP client."""
    now = int(time.time())
    event = {"id": 42, "sref": "service:", "title": "Live", "begin_timestamp": now - 60, "duration_sec": 3600}
    future = {"id": 43, "sref": "service:", "title": "Later", "begin_timestamp": now + 3540, "duration_sec": 3600}
    state = {"standby": True, "service": "other:", "writes": []}

    async def endpoint(request):
        path = request.path
        if path == "/api/timerlist":
            return web.json_response({"timers": []})
        if path == "/api/movielist":
            return web.json_response({"movies": []})
        if path == "/api/bouquets":
            assert request.query["stype"] == "tv"
            return web.json_response({"bouquets": [["bouquet:", "TV"]]})
        if path == "/api/getservices":
            assert request.query["sRef"] == "bouquet:"
            return web.json_response({"services": [{"servicereference": "service:", "servicename": "Station"}]})
        if path == "/api/epgmulti":
            start = int(request.query["time"])
            events = [
                item for item in (event, future)
                if item["begin_timestamp"] < start + 7200
                and item["begin_timestamp"] + item["duration_sec"] > start
            ]
            return web.json_response({"events": events})
        if path == "/api/powerstate":
            if "newstate" in request.query:
                assert request.query["newstate"] == "4"
                state["writes"].append("wake")
                state["standby"] = False
            return web.json_response({"result": True, "instandby": state["standby"]})
        if path == "/api/zap":
            assert request.query["sRef"] == "service:"
            state["writes"].append("zap")
            state["service"] = request.query["sRef"]
            return web.json_response({"result": True})
        if path == "/api/getcurrent":
            return web.json_response({"info": {"result": True, "ref": state["service"]}})
        raise AssertionError(f"Unexpected receiver endpoint: {path}")

    app = web.Application()
    app.router.add_get("/api/{endpoint}", endpoint)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={"enable_receiver_control": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    try:
        ws = await hass_ws_client()
        await ws.send_json_auto_id({
            "type": f"{DOMAIN}/epg/current", "entry_id": entry.entry_id,
            "kind": "tv", "bouquet": "bouquet:", "start_timestamp": "now",
        })
        result = (await ws.receive_json())["result"]
        assert result["receiver_control_available"] is True
        current = result["programs"][0]["current"]
        request = {
            "type": f"{DOMAIN}/receiver/zap", "entry_id": entry.entry_id,
            "bouquet": "bouquet:", "sref": current["sref"], "event_id": current["id"],
            "begin_timestamp": current["begin_timestamp"], "end_timestamp": current["end_timestamp"],
            "wake_confirmed": False,
        }
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "wake_confirmation_required"
        assert state["writes"] == []
        await ws.send_json_auto_id({**request, "wake_confirmed": True})
        assert (await ws.receive_json())["result"]["outcome"] == "switched"
        assert state["writes"] == ["wake", "zap"]
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "switched"
        assert state["writes"] == ["wake", "zap", "zap"]
        await ws.send_json_auto_id({
            **request, "event_id": future["id"], "begin_timestamp": future["begin_timestamp"],
            "end_timestamp": future["begin_timestamp"] + future["duration_sec"],
        })
        assert not (await ws.receive_json())["success"]
        assert state["writes"] == ["wake", "zap", "zap"]
    finally:
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_zap_requires_current_unique_tv_event_and_standby_confirmation(
    hass, hass_ws_client, hass_read_only_access_token,
):
    """Revalidate identity and permissions, then wake only after explicit consent."""
    now = int(time.time())
    event = {"id": 42, "sref": "service:", "title": "Live", "begin_timestamp": now - 60, "duration_sec": 3600}
    request = {
        "type": f"{DOMAIN}/receiver/zap", "bouquet": "bouquet:", "sref": "service:",
        "event_id": 42, "begin_timestamp": now - 60, "end_timestamp": now + 3540,
        "wake_confirmed": False,
    }
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={"enable_receiver_control": True},
    )
    entry.add_to_hass(hass)
    state = {"standby": True, "service": "other:", "events": [event]}

    async def wake():
        state["standby"] = False

    async def zap(service):
        state["service"] = service

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg",
              side_effect=lambda _bouquet, start: tuple(state["events"]) if start < now + 3540 else ()),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_standby", side_effect=lambda: state["standby"]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_current_service",
              side_effect=[ResponseError("Not ready"), "service:", "service:"]),
        patch("custom_components.vuplus_manager.websocket_receiver.asyncio.sleep"),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_wake_receiver", side_effect=wake) as wake_call,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_zap", side_effect=zap) as zap_call,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        request["entry_id"] = entry.entry_id
        ws = await hass_ws_client()
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        current = {"type": f"{DOMAIN}/epg/current", "entry_id": entry.entry_id,
                   "kind": "tv", "bouquet": "bouquet:", "start_timestamp": "now"}
        await ws.send_json_auto_id(current.copy())
        assert (await ws.receive_json())["result"]["receiver_control_available"] is True
        await readonly.send_json_auto_id(current.copy())
        assert (await readonly.receive_json())["result"]["receiver_control_available"] is False
        await readonly.send_json_auto_id({"type": f"{DOMAIN}/receiver/status", "entry_id": entry.entry_id})
        assert (await readonly.receive_json())["result"] == {
            "standby": True, "control_available": False, "power_control_available": False,
        }
        hass.config_entries.async_update_entry(entry, options={})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "receiver_unavailable"
        hass.config_entries.async_update_entry(entry, options={"enable_receiver_control": True})
        await readonly.send_json_auto_id(request.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "wake_confirmation_required"
        wake_call.assert_not_awaited()
        zap_call.assert_not_awaited()

        for changed in (
            {"begin_timestamp": now + 60, "end_timestamp": now + 3660},
            {"end_timestamp": now - 1},
            {"event_id": 43},
            {"sref": "unlisted:"},
        ):
            await ws.send_json_auto_id({**request, **changed, "wake_confirmed": True})
            assert not (await ws.receive_json())["success"]
        state["events"] = [event, {**event, "id": 43}]
        await ws.send_json_auto_id({**request, "wake_confirmed": True})
        assert not (await ws.receive_json())["success"]
        wake_call.assert_not_awaited()
        zap_call.assert_not_awaited()

        state["events"] = [event]
        await ws.send_json_auto_id({**request, "wake_confirmed": True})
        assert (await ws.receive_json())["result"]["outcome"] == "switched"
        wake_call.assert_awaited_once()
        zap_call.assert_awaited_once_with("service:")

        zap_call.reset_mock()
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "switched"
        wake_call.assert_awaited_once()
        zap_call.assert_awaited_once_with("service:")
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_standby_race_does_not_wake_without_confirmation(hass, hass_ws_client):
    """Reject a receiver that enters standby immediately before switching."""
    now = int(time.time())
    event = {"id": 1, "sref": "service:", "title": "Live", "begin_timestamp": now - 60, "duration_sec": 3600}
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={"enable_receiver_control": True},
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", return_value=(event,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_standby", side_effect=[False, True]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_wake_receiver") as wake,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_zap") as zap,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({
            "type": f"{DOMAIN}/receiver/zap", "entry_id": entry.entry_id, "bouquet": "bouquet:",
            "sref": "service:", "event_id": 1, "begin_timestamp": now - 60,
            "end_timestamp": now + 3540, "wake_confirmed": False,
        })
        assert (await ws.receive_json())["error"]["code"] == "wake_confirmation_required"
        wake.assert_not_awaited()
        zap.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_zap_timeout_blocks_another_write(hass, hass_ws_client):
    """An uncertain receiver write must not be retried automatically or manually."""
    now = int(time.time())
    event = {"id": 1, "sref": "service:", "title": "Live", "begin_timestamp": now - 60, "duration_sec": 3600}
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={"enable_receiver_control": True},
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", return_value=(event,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_standby", return_value=False),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_zap", side_effect=ConnectionError("timeout")) as write,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {
            "type": f"{DOMAIN}/receiver/zap", "entry_id": entry.entry_id, "bouquet": "bouquet:",
            "sref": "service:", "event_id": 1, "begin_timestamp": now - 60,
            "end_timestamp": now + 3540, "wake_confirmed": False,
        }
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "receiver_uncertain"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "receiver_unavailable"
        write.assert_awaited_once()
        assert await hass.config_entries.async_unload(entry.entry_id)
