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
        assert flow["data_schema"]({}) == {"enable_epg_timer_create": False}
        result = await hass.config_entries.options.async_configure(flow["flow_id"], {"enable_epg_timer_create": True})
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert entry.options["enable_epg_timer_create"] is True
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
