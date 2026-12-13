"""Tests for the read-only OpenWebif client."""

import asyncio

from aiohttp import web
import pytest

from custom_components.vuplus_manager.client import (
    ApiError,
    AuthenticationError,
    ConnectionError,
    OpenWebifClient,
    ResponseError,
)
from custom_components.vuplus_manager.timers import EditableTimerIdentity

pytestmark = pytest.mark.enable_socket


@pytest.mark.asyncio
async def test_receiver_control_validates_state_and_encodes_service(aiohttp_client):
    """Require explicit standby and write results, and encode service references."""
    async def power(request):
        if "newstate" in request.query:
            assert request.query["newstate"] == "4"
            return web.json_response({"result": True, "instandby": False})
        return web.json_response({"result": True, "instandby": True})

    async def zap(request):
        assert request.query["sRef"] == "service:&"
        return web.json_response({"result": True})

    async def current(_request):
        return web.json_response({"info": {"result": True, "ref": "service:&"}})

    app = web.Application()
    app.router.add_get("/api/powerstate", power)
    app.router.add_get("/api/zap", zap)
    app.router.add_get("/api/getcurrent", current)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port)
    assert await client.async_get_standby() is True
    await client.async_wake_receiver()
    await client.async_zap("service:&")
    assert await client.async_get_current_service() == "service:&"


@pytest.mark.asyncio
@pytest.mark.parametrize("payload", [
    {"result": True, "instandby": "false"},
    {"result": True},
    {"instandby": True},
])
async def test_receiver_rejects_unknown_standby_state(aiohttp_client, payload):
    """Do not treat malformed or unconfirmed power state as a known state."""
    async def power(_request):
        return web.json_response(payload)

    app = web.Application()
    app.router.add_get("/api/powerstate", power)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port)
    with pytest.raises(ResponseError):
        await client.async_get_standby()


@pytest.mark.asyncio
async def test_search_encodes_query_and_accepts_wrong_content_type(aiohttp_client):
    """Preserve search text and parse JSON returned as HTML."""
    async def search(request):
        assert request.query["search"] == "F1 & Nürburgring"
        return web.Response(text='{"events": [{"id": 42}]}', content_type="text/html")

    app = web.Application()
    app.router.add_get("/api/epgsearch", search)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(
        test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port
    )
    assert await client.async_search_epg("F1 & Nürburgring") == ({"id": 42},)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (401, "unauthorized", AuthenticationError),
        (500, "server error", ResponseError),
        (200, "not json", ResponseError),
        (200, '{"result": false, "message": "conflict"}', ApiError),
        (200, '{"timers": null}', ResponseError),
    ],
)
async def test_receiver_failures_are_distinguished(aiohttp_client, status, body, error):
    """Reject auth, HTTP, JSON, API and list-shape failures."""
    async def timer_list(request):
        return web.Response(status=status, text=body)

    app = web.Application()
    app.router.add_get("/api/timerlist", timer_list)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(
        test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port
    )
    with pytest.raises(error):
        await client.async_get_timers()


@pytest.mark.asyncio
async def test_timeout_is_not_reported_as_success(aiohttp_client, monkeypatch):
    """Turn a request timeout into a connection error."""
    async def timer_list(request):
        await asyncio.sleep(0.1)
        return web.json_response({"timers": []})

    app = web.Application()
    app.router.add_get("/api/timerlist", timer_list)
    test_client = await aiohttp_client(app)
    monkeypatch.setattr("custom_components.vuplus_manager.client.DEFAULT_TIMEOUT", 0.01)
    client = OpenWebifClient(
        test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port
    )
    with pytest.raises(ConnectionError):
        await client.async_get_timers()


@pytest.mark.asyncio
async def test_authentication_and_redirect_are_not_forwarded(aiohttp_client):
    """Send configured basic auth but never follow receiver redirects."""
    async def timer_list(request):
        assert request.headers["Authorization"].startswith("Basic ")
        raise web.HTTPFound(location="http://example.invalid/")

    app = web.Application()
    app.router.add_get("/api/timerlist", timer_list)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(
        test_client.session,
        scheme="http",
        host="127.0.0.1",
        port=test_client.server.port,
        username="user",
        password="secret",
    )
    with pytest.raises(ResponseError, match="HTTP 302"):
        await client.async_get_timers()


@pytest.mark.asyncio
@pytest.mark.parametrize(("payload", "expected"), [
    ({"result": True, "message": "Created"}, None),
    ({"result": False, "message": "Conflict"}, ApiError),
    ({"message": "Created"}, ResponseError),
    ({"result": True}, ResponseError),
    ({"result": 1, "message": "Created"}, ResponseError),
])
async def test_create_requires_explicit_receiver_result(aiohttp_client, payload, expected):
    """Encode identifiers and distinguish rejection from malformed success."""
    async def create(request):
        assert request.query["sRef"] == "service:&"
        assert request.query["eventid"] == "42"
        return web.json_response(payload)

    app = web.Application()
    app.router.add_get("/api/timeraddbyeventid", create)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port)
    if expected:
        with pytest.raises(expected):
            await client.async_create_epg_timer("service:&", 42)
    else:
        assert await client.async_create_epg_timer("service:&", 42) == "Created"


@pytest.mark.asyncio
async def test_browse_requests_encode_receiver_parameters(aiohttp_client):
    """Request the tested bouquet, service and two-hour EPG endpoints."""
    async def bouquets(request):
        assert request.query["stype"] == "tv"
        return web.json_response({"bouquets": [["bouquet:&", "Test"]]})

    async def services(request):
        assert request.query["sRef"] == "bouquet:&"
        return web.json_response({"services": [{"servicereference": "service:", "servicename": "Station"}]})

    async def epg(request):
        assert request.query["bRef"] == "bouquet:&"
        assert request.query["time"] == "100"
        assert request.query["endTime"] == "120"
        return web.json_response({"events": []})

    app = web.Application()
    app.router.add_get("/api/bouquets", bouquets)
    app.router.add_get("/api/getservices", services)
    app.router.add_get("/api/epgmulti", epg)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port)
    assert await client.async_get_bouquets("tv") == [{"ref": "bouquet:&", "name": "Test"}]
    assert len(await client.async_get_services("bouquet:&")) == 1
    assert await client.async_get_bouquet_epg("bouquet:&", 100) == ()


@pytest.mark.asyncio
async def test_manual_timer_write_parameters(aiohttp_client):
    """Use only the tested fields and encode receiver identity safely."""
    repeats = []
    async def write(request):
        assert request.query["sRef"] == "service:&"
        assert request.query["begin"] == "100"
        assert request.query["end"] == "200"
        if request.path.endswith("timeradd"):
            assert request.query["name"] == "Test & title"
            assert request.query["disabled"] == "1"
            repeats.append(request.query.get("repeated"))
        return web.json_response({"result": True, "message": "OK"})

    app = web.Application()
    for path in ("/api/timeradd", "/api/timertogglestatus", "/api/timerdelete"):
        app.router.add_get(path, write)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port)
    assert await client.async_create_manual_timer("service:&", 100, 200, "Test & title") == "OK"
    assert await client.async_create_manual_timer("service:&", 100, 200, "Test & title", 80) == "OK"
    assert repeats == [None, "80"]
    assert await client.async_change_timer_state("toggle", "service:&", 100, 200) == "OK"
    assert await client.async_change_timer_state("delete", "service:&", 100, 200) == "OK"
    with pytest.raises(ValueError):
        await client.async_change_timer_state("other", "service:&", 100, 200)


@pytest.mark.asyncio
@pytest.mark.parametrize("disabled", [0, 1])
async def test_rename_sends_preserved_timer_properties(aiohttp_client, disabled):
    """Keep the original identity and preserve the observed default settings."""
    async def rename(request):
        assert dict(request.query) == {
            "sRef": "service:&", "begin": "100", "end": "200",
            "channelOld": "service:&", "beginOld": "100", "endOld": "200",
            "name": "Großer Preis ÄÖÜäöüß & name", "description": "Test & description",
            "disabled": str(disabled), "justplay": "0", "afterevent": "3", "repeated": "0",
            "vpsplugin_enabled": "0", "vpsplugin_overwrite": "0", "vpsplugin_time": "-1",
        }
        return web.json_response({"result": True, "message": "OK"})

    app = web.Application()
    app.router.add_get("/api/timerchange", rename)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port)
    identity: EditableTimerIdentity = {
        "sref": "service:&", "begin": 100, "end": 200, "name": "Old",
        "disabled": disabled, "description": "Test & description", "eit": 42,
    }
    assert await client.async_rename_timer(identity, "Großer Preis ÄÖÜäöüß & name") == "OK"


@pytest.mark.asyncio
@pytest.mark.parametrize("disabled", [0, 1])
async def test_reschedule_preserves_original_identity_and_properties(aiohttp_client, disabled):
    """Send new times while preserving the original identity and description."""
    async def change(request):
        assert request.query["begin"] == "160"
        assert request.query["end"] == "260"
        assert request.query["beginOld"] == "100"
        assert request.query["endOld"] == "200"
        assert request.query["name"] == "Großer Preis"
        assert request.query["description"] == "Description"
        assert request.query["disabled"] == str(disabled)
        return web.json_response({"result": True, "message": "OK"})

    app = web.Application()
    app.router.add_get("/api/timerchange", change)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port)
    identity: EditableTimerIdentity = {
        "sref": "service:", "begin": 100, "end": 200, "name": "Großer Preis",
        "disabled": disabled, "description": "Description", "eit": 42,
    }
    assert await client.async_reschedule_timer(identity, 160, 260) == "OK"


@pytest.mark.asyncio
@pytest.mark.parametrize(("repeated", "vps"), [(1, False), (5, False), (0, True)])
async def test_reschedule_preserves_extended_timer_parameters(aiohttp_client, repeated, vps):
    """Transmit the verified recurrence and VPS settings on a one-minute shift."""
    async def change(request):
        assert request.query["begin"] == "160"
        assert request.query["end"] == "260"
        assert request.query["beginOld"] == "100"
        assert request.query["endOld"] == "200"
        assert request.query["repeated"] == str(repeated)
        assert request.query["vpsplugin_enabled"] == str(int(vps))
        assert request.query["vpsplugin_overwrite"] == str(int(vps))
        assert request.query["vpsplugin_time"] == "-1"
        return web.json_response({"result": True, "message": "OK"})

    app = web.Application()
    app.router.add_get("/api/timerchange", change)
    test_client = await aiohttp_client(app)
    client = OpenWebifClient(test_client.session, scheme="http", host="127.0.0.1", port=test_client.server.port)
    identity: EditableTimerIdentity = {
        "sref": "service:", "begin": 100, "end": 200, "name": "Name",
        "disabled": 1, "description": "Description", "eit": 42,
        "repeated": repeated, "vpsplugin_enabled": vps, "vpsplugin_overwrite": vps,
    }
    assert await client.async_reschedule_timer(identity, 160, 260) == "OK"
