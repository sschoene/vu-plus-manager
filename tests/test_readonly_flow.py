"""Exercise the read-only integration against a local OpenWebif stub."""

import base64

from aiohttp import web
import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.data_entry_flow import FlowResultType

from custom_components.vuplus_manager.const import CONF_SCHEME, DOMAIN

pytest_plugins = "pytest_homeassistant_custom_component"
pytestmark = pytest.mark.enable_socket


@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    """Allow Home Assistant to load the custom component."""
    return enable_custom_integrations


@pytest.mark.asyncio
async def test_readonly_receiver_flow(hass, hass_ws_client, aiohttp_server):
    """Configure against the stub, search, list recordings, and unload."""
    calls = []
    auth = "Basic " + base64.b64encode(b"test:secret").decode()

    async def timers(request):
        """Return a timer only to an authenticated client."""
        calls.append(request.path)
        if request.headers.get("Authorization") != auth:
            return web.Response(status=401)
        return web.json_response(
            {"timers": [{"serviceref": "service:", "eit": 42, "disabled": 1}]}
        )

    async def movies(request):
        """Return one recording with a private filename."""
        calls.append(request.path)
        if request.headers.get("Authorization") != auth:
            return web.Response(status=401)
        return web.json_response(
            {"movies": [{"eventname": "Practice", "servicename": "Station", "recordingtime": 100, "filename": "/private/test.ts"}]}
        )

    async def epg(request):
        """Return one event using OpenWebif's observed content type."""
        calls.append(request.path)
        assert request.headers.get("Authorization") == auth
        assert request.query["search"] == "F1 & test"
        return web.json_response(
            {"events": [{"id": 42, "sref": "service:", "title": "Practice", "begin_timestamp": 100, "duration_sec": 60}]},
            content_type="text/html",
        )

    app = web.Application()
    app.router.add_get("/api/timerlist", timers)
    app.router.add_get("/api/movielist", movies)
    app.router.add_get("/api/epgsearch", epg)
    server = await aiohttp_server(app)
    connection = {
        CONF_HOST: "127.0.0.1",
        CONF_SCHEME: "http",
        CONF_PORT: server.port,
        CONF_USERNAME: "test",
        CONF_PASSWORD: "wrong",
    }

    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}, data=connection
    )
    assert flow["type"] == FlowResultType.FORM
    assert flow["errors"]["base"] == "invalid_auth"
    flow = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**connection, CONF_PASSWORD: "secret"}
    )
    assert flow["type"] == FlowResultType.CREATE_ENTRY
    entry = flow["result"]
    await hass.async_block_till_done()
    assert entry.entry_id in hass.data[DOMAIN]

    websocket = await hass_ws_client()
    await websocket.send_json_auto_id(
        {"type": f"{DOMAIN}/epg/search", "entry_id": entry.entry_id, "query": "F1 & test"}
    )
    result = await websocket.receive_json()
    assert result["success"]
    assert result["result"]["events"][0]["timer_status"] == "disabled"
    await websocket.send_json_auto_id(
        {"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id}
    )
    result = await websocket.receive_json()
    assert result["success"]
    assert result["result"]["recordings"][0]["title"] == "Practice"
    assert "/private/" not in str(result)

    await websocket.send_json_auto_id({"type": f"{DOMAIN}/status", "entry_id": entry.entry_id})
    result = await websocket.receive_json()
    assert result["success"]
    assert result["result"]["capabilities"]["epg_search"]["available"]
    assert not result["result"]["capabilities"]["recording_delete"]["available"]
    assert not result["result"]["capabilities"]["autotimer"]["available"]
    assert set(calls) == {"/api/timerlist", "/api/movielist", "/api/epgsearch"}
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_browse_against_local_receiver(hass, hass_ws_client, aiohttp_server):
    """Read bouquet services and a window through the full integration path."""
    async def timers(_request):
        return web.json_response({"timers": []})

    async def movies(_request):
        return web.json_response({"movies": []})

    async def bouquets(request):
        assert request.query["stype"] == "tv"
        return web.json_response({"bouquets": [["bouquet:", "Test bouquet"]]})

    async def services(request):
        assert request.query["sRef"] == "bouquet:"
        return web.json_response({"services": [{"servicereference": "service:", "servicename": "Station"}]})

    async def epg(request):
        assert request.query["bRef"] == "bouquet:"
        assert request.query["endTime"] == "120"
        start = int(request.query["time"])
        return web.json_response({"events": [{
            "id": 42, "sref": "service:", "title": "Test",
            "begin_timestamp": start, "duration_sec": 600,
        }]})

    app = web.Application()
    app.router.add_get("/api/timerlist", timers)
    app.router.add_get("/api/movielist", movies)
    app.router.add_get("/api/bouquets", bouquets)
    app.router.add_get("/api/getservices", services)
    app.router.add_get("/api/epgmulti", epg)
    server = await aiohttp_server(app)
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
    )
    entry = flow["result"]
    await hass.async_block_till_done()
    ws = await hass_ws_client()
    await ws.send_json_auto_id({"type": f"{DOMAIN}/epg/bouquets", "entry_id": entry.entry_id, "kind": "tv"})
    assert (await ws.receive_json())["result"]["bouquets"][0]["ref"] == "bouquet:"
    await ws.send_json_auto_id({
        "type": f"{DOMAIN}/epg/browse", "entry_id": entry.entry_id,
        "kind": "tv", "bouquet": "bouquet:", "day_offset": 1,
    })
    result = await ws.receive_json()
    assert result["success"]
    assert result["result"]["events"][0]["timer_status"] == "none"
    assert result["result"]["end"] - result["result"]["start"] == 7200
    await ws.send_json_auto_id({
        "type": f"{DOMAIN}/epg/current", "entry_id": entry.entry_id,
        "kind": "tv", "bouquet": "bouquet:", "day_offset": 1,
    })
    current = (await ws.receive_json())["result"]
    assert current["coverage"] == "bounded"
    assert current["end"] - current["start"] == 8 * 3600
    assert current["programs"][0]["current"]["timer_status"] == "none"
    assert current["programs"][0]["next_status"] == "candidate"
    assert await hass.config_entries.async_unload(entry.entry_id)
