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

pytestmark = pytest.mark.enable_socket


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
