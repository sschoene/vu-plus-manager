"""Tests for optional, bounded TMDB lookups."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vuplus_manager.const import CONF_SCHEME, DOMAIN
from custom_components.vuplus_manager.models import ReceiverData
from custom_components.vuplus_manager.tmdb import TmdbClient, TmdbError

pytestmark = pytest.mark.enable_socket


@pytest.mark.asyncio
async def test_search_details_and_cache(hass, aiohttp_server):
    """Keep ambiguous matches selectable and cache successful lookups."""
    calls = []

    async def search(request):
        calls.append(("search", request.query.get("query"), request.headers.get("Authorization")))
        return web.json_response({"total_pages": 1, "total_results": 2, "results": [
            {"id": 1, "title": "Test", "release_date": "2020-01-01"},
            {"id": 2, "title": "Test", "release_date": "2022-01-01"},
        ]})

    async def details(request):
        calls.append(("details", request.match_info["id"]))
        return web.json_response({"id": 2, "title": "Test", "release_date": "2022-01-01",
                                  "overview": "Description", "vote_average": 7.5,
                                  "vote_count": 42, "poster_path": "/example-poster.jpg",
                                  "external_ids": {"imdb_id": "tt1234567"}})

    app = web.Application()
    app.router.add_get("/3/search/movie", search)
    app.router.add_get("/3/movie/{id}", details)
    server = await aiohttp_server(app)
    client = TmdbClient(async_get_clientsession(hass), "example-token", base_url=str(server.make_url("/3")).rstrip("/"))
    matches = await client.search("Test", "de")
    assert matches == {"matches": [{"id": 1, "title": "Test", "year": "2020"}, {"id": 2, "title": "Test", "year": "2022"}], "complete": True}
    assert await client.search("Test", "de") == matches
    result = await client.details(2, "de")
    assert result["imdb_id"] == "tt1234567"
    assert result["poster_path"] == "/example-poster.jpg"
    assert result["rating"] == 7.5 and result["votes"] == 42
    assert await client.details(2, "de") == result
    assert calls == [("search", "Test", "Bearer example-token"), ("details", "2")]


@pytest.mark.asyncio
@pytest.mark.parametrize("poster", [None, "/poster_2.png", "//evil.example/x.jpg", "/../x.jpg", "https://evil.example/x.jpg"])
async def test_movie_poster_path_is_validated(hass, aiohttp_server, poster):
    async def details(request):
        return web.json_response({"id": 2, "title": "Test", "vote_average": 7,
                                  "vote_count": 10, "poster_path": poster, "external_ids": {}})

    app = web.Application()
    app.router.add_get("/3/movie/{id}", details)
    server = await aiohttp_server(app)
    client = TmdbClient(async_get_clientsession(hass), "example-token", base_url=str(server.make_url("/3")).rstrip("/"))
    if poster is None or poster == "/poster_2.png":
        assert (await client.details(2, "en"))["poster_path"] == poster
    else:
        with pytest.raises(TmdbError, match="poster path"):
            await client.details(2, "en")


@pytest.mark.asyncio
async def test_errors_are_not_cached_or_exposed(hass, aiohttp_server):
    """A failed request must not be cached or leak the authorization token."""
    calls = 0

    async def search(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return web.Response(status=429, text="example-token")
        return web.json_response({"results": [], "total_pages": 0, "total_results": 0})

    app = web.Application()
    app.router.add_get("/3/search/movie", search)
    server = await aiohttp_server(app)
    client = TmdbClient(async_get_clientsession(hass), "example-token", base_url=str(server.make_url("/3")).rstrip("/"))
    with pytest.raises(TmdbError) as error:
        await client.search("Test", "en")
    assert "example-token" not in str(error.value)
    assert await client.search("Test", "en") == {"matches": [], "complete": True}
    assert await client.search("Test", "en") == {"matches": [], "complete": True}
    assert calls == 2


@pytest.mark.asyncio
async def test_concurrent_searches_share_cached_result(hass, aiohttp_server):
    """Simultaneous requests for the same title send only one request."""
    calls = 0

    async def search(request):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.01)
        return web.json_response({"results": [], "total_pages": 0, "total_results": 0})

    app = web.Application()
    app.router.add_get("/3/search/movie", search)
    server = await aiohttp_server(app)
    client = TmdbClient(async_get_clientsession(hass), "example-token", base_url=str(server.make_url("/3")).rstrip("/"))
    assert await asyncio.gather(client.search("Test", "en"), client.search("Test", "en")) == [
        {"matches": [], "complete": True}, {"matches": [], "complete": True}]
    assert calls == 1


@pytest.mark.asyncio
async def test_invalid_result_is_not_cached(hass, aiohttp_server):
    """Invalid responses raise an error and can be retried."""
    calls = 0

    async def search(request):
        nonlocal calls
        calls += 1
        return web.json_response({"results": [{"id": -1, "title": "Bad"}] if calls == 1 else [],
                                  "total_pages": 1, "total_results": 1 if calls == 1 else 0})

    app = web.Application()
    app.router.add_get("/3/search/movie", search)
    server = await aiohttp_server(app)
    client = TmdbClient(async_get_clientsession(hass), "example-token", base_url=str(server.make_url("/3")).rstrip("/"))
    with pytest.raises(TmdbError):
        await client.search("Test", "en")
    assert await client.search("Test", "en") == {"matches": [], "complete": True}
    assert calls == 2


@pytest.mark.asyncio
async def test_search_marks_unexamined_pages_as_incomplete(hass, aiohttp_server):
    """A later page could contain another exact match."""
    async def search(request):
        return web.json_response({"results": [{"id": 1, "title": "Test"}],
                                  "total_pages": 2, "total_results": 21})

    app = web.Application()
    app.router.add_get("/3/search/movie", search)
    server = await aiohttp_server(app)
    client = TmdbClient(async_get_clientsession(hass), "example-token",
                        base_url=str(server.make_url("/3")).rstrip("/"))
    assert await client.search("Test", "en") == {
        "matches": [{"id": 1, "title": "Test", "year": ""}], "complete": False,
    }


@pytest.mark.asyncio
async def test_cache_expires_and_evicts_old_entries(hass, aiohttp_server):
    """Keep the cache bounded and refetch expired values."""
    calls = []

    async def search(request):
        calls.append(request.query["query"])
        return web.json_response({"results": [], "total_pages": 0, "total_results": 0})

    app = web.Application()
    app.router.add_get("/3/search/movie", search)
    server = await aiohttp_server(app)
    client = TmdbClient(async_get_clientsession(hass), "example-token",
                        base_url=str(server.make_url("/3")).rstrip("/"))
    clock = SimpleNamespace(monotonic=lambda: 0)
    with patch("custom_components.vuplus_manager.tmdb.time", clock), patch(
        "custom_components.vuplus_manager.tmdb._MAX_CACHE", 2
    ), patch("custom_components.vuplus_manager.tmdb._CACHE_SECONDS", 10):
        for title in ("One", "Two", "Three", "One"):
            await client.search(title, "en")
        assert calls == ["One", "Two", "Three", "One"]
        clock.monotonic = lambda: 11
        await client.search("One", "en")
        assert calls == ["One", "Two", "Three", "One", "One"]


@pytest.mark.asyncio
async def test_disabling_prevents_queued_external_requests(hass, aiohttp_server):
    """Recheck opt-in after waiting for another lookup to finish."""
    calls = 0
    started = asyncio.Event()
    release = asyncio.Event()
    enabled = True

    async def search(request):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return web.json_response({"results": [], "total_pages": 0, "total_results": 0})

    app = web.Application()
    app.router.add_get("/3/search/movie", search)
    server = await aiohttp_server(app)
    client = TmdbClient(async_get_clientsession(hass), "example-token",
                        base_url=str(server.make_url("/3")).rstrip("/"), enabled=lambda: enabled)
    first = asyncio.create_task(client.search("First", "en"))
    await started.wait()
    second = asyncio.create_task(client.search("Second", "en"))
    await asyncio.sleep(0)
    enabled = False
    release.set()
    assert await first == {"matches": [], "complete": True}
    with pytest.raises(TmdbError):
        await second
    assert calls == 1


@pytest.mark.asyncio
async def test_tmdb_options_keep_replace_and_remove_token(hass, enable_custom_integrations):
    """Keep the secret out of form defaults, and require opt-in with a token."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               new_callable=AsyncMock, return_value=ReceiverData((), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        values = flow["data_schema"]({})
        result = await hass.config_entries.options.async_configure(flow["flow_id"], {**values, "enable_tmdb": True})
        assert result["errors"]["base"] == "invalid_tmdb_config"
        result = await hass.config_entries.options.async_configure(
            flow["flow_id"], {**values, "enable_tmdb": True, "tmdb_token": "secret-one"})
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert entry.data["tmdb_token"] == "secret-one"
        assert "tmdb_token" not in entry.options
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        values = flow["data_schema"]({})
        assert "tmdb_token" not in values
        await hass.config_entries.options.async_configure(flow["flow_id"], values)
        assert entry.data["tmdb_token"] == "secret-one"
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        values = flow["data_schema"]({})
        await hass.config_entries.options.async_configure(flow["flow_id"], {**values, "tmdb_token": "secret-two"})
        assert entry.data["tmdb_token"] == "secret-two"
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        values = flow["data_schema"]({})
        await hass.config_entries.options.async_configure(
            flow["flow_id"], {**values, "enable_tmdb": False, "remove_tmdb_token": True})
        assert "tmdb_token" not in entry.data
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_tmdb_websocket_opt_in_and_sanitized_errors(hass, hass_ws_client, enable_custom_integrations):
    """Block external lookups until enabled and never reveal provider errors."""
    entry = MockConfigEntry(domain=DOMAIN, data={
        CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80, "tmdb_token": "secret-one",
    })
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch.object(TmdbClient, "search", new_callable=AsyncMock,
                     return_value={"matches": [{"id": 2, "title": "Test", "year": "2022"}], "complete": True}) as search,
        patch.object(TmdbClient, "details", new_callable=AsyncMock,
                     side_effect=TmdbError("secret-one")) as details,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": "config_entries/get", "domain": DOMAIN})
        assert "secret-one" not in str(await ws.receive_json())
        request = {"type": f"{DOMAIN}/tmdb/search", "entry_id": entry.entry_id, "title": "Test", "language": "en"}
        await ws.send_json_auto_id(request)
        assert (await ws.receive_json())["error"]["code"] == "tmdb_disabled"
        search.assert_not_awaited()
        hass.config_entries.async_update_entry(entry, options={"enable_tmdb": True})
        await ws.send_json_auto_id(request)
        result = await ws.receive_json()
        assert result["result"]["matches"][0]["id"] == 2
        search.assert_awaited_once_with("Test", "en")
        await ws.send_json_auto_id({"type": f"{DOMAIN}/tmdb/details", "entry_id": entry.entry_id,
                                    "movie_id": 2, "language": "en"})
        result = await ws.receive_json()
        assert result["error"]["code"] == "tmdb_error"
        assert "secret-one" not in str(result)
        details.assert_awaited_once_with(2, "en")
        for movie_id in (True, -1):
            await ws.send_json_auto_id({"type": f"{DOMAIN}/tmdb/details", "entry_id": entry.entry_id,
                                        "movie_id": movie_id, "language": "en"})
            assert not (await ws.receive_json())["success"]
        details.assert_awaited_once()
        hass.config_entries.async_update_entry(entry, options={"enable_tmdb": False})
        await ws.send_json_auto_id(request)
        assert (await ws.receive_json())["error"]["code"] == "tmdb_disabled"
        assert await hass.config_entries.async_unload(entry.entry_id)
