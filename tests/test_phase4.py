"""Exercise folder navigation and disabled AutoTimer management against local HTTP."""

from copy import deepcopy
from unittest.mock import AsyncMock, patch
from xml.etree.ElementTree import Element, SubElement, tostring

from aiohttp import web
import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vuplus_manager.autotimer import parse_rules, public_rule, rule_fingerprint
from custom_components.vuplus_manager.client import AuthenticationError, OpenWebifClient, ResponseError
from custom_components.vuplus_manager.const import CONF_INCLUDE_RADIO, CONF_SCHEME, DOMAIN
from custom_components.vuplus_manager.models import InvalidResponse, ReceiverData
from custom_components.vuplus_manager.websocket_autotimer import _token

pytest_plugins = "pytest_homeassistant_custom_component"
pytestmark = pytest.mark.enable_socket


@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    """Allow the custom integration to load in the Home Assistant test harness."""
    return enable_custom_integrations


@pytest.mark.asyncio
async def test_recording_folders_and_filtered_pages(hass, hass_ws_client, aiohttp_server):
    """Keep paths server-side, discover nested bookmarks and query selected folders."""
    calls = []

    async def locations(request):
        """Return configured roots."""
        return web.json_response({"result": True, "locations": ["/private/movie/", "/private/archive/"]})

    async def movies(request):
        """Echo the requested directory and return representative recording metadata."""
        directory = request.query["dirname"]
        calls.append(directory)
        if directory == "/private/movie/nested":
            return web.json_response({"directory": directory + "/", "bookmarks": [], "movies": []})
        return web.json_response({
            "directory": directory + "/", "bookmarks": ["nested/"] if directory == "/private/movie" else [],
            "movies": [
                {"eventname": "First", "servicename": "Station", "recordingtime": 100, "filename": "/private/file.ts"},
                {"eventname": "Second", "description": "First episode", "servicename": "Station", "recordingtime": 200},
            ],
        })

    app = web.Application()
    app.router.add_get("/api/getlocations", locations)
    app.router.add_get("/api/movielist", movies)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               new_callable=AsyncMock, return_value=ReceiverData((), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/recordings/folders", "entry_id": entry.entry_id})
        result = (await ws.receive_json())["result"]
        assert "/private" not in str(result)
        folder_id = next(item["id"] for item in result["folders"] if item["name"] == "movie")
        request = {"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id, "folder_id": folder_id,
                   "query": "FIRST", "service": "Station", "sort": "date_desc", "limit": 1}
        await ws.send_json_auto_id(request.copy())
        result = (await ws.receive_json())["result"]
        assert result["total"] == 2 and result["recordings"][0]["title"] == "Second"
        assert result["services"] == ["Station"] and not result["stale"]
        assert "/private" not in str(result)
        await ws.send_json_auto_id({**request, "offset": 1})
        assert (await ws.receive_json())["result"]["recordings"][0]["title"] == "First"
        await ws.send_json_auto_id({"type": f"{DOMAIN}/recordings/folders", "entry_id": entry.entry_id, "folder_id": folder_id})
        result = (await ws.receive_json())["result"]
        nested_id = next(item["id"] for item in result["folders"] if item["name"] == "nested")
        await ws.send_json_auto_id({**request, "folder_id": nested_id})
        nested_result = (await ws.receive_json())["result"]
        assert nested_result["recordings"] == [] and nested_result["total"] == 0
        assert "/private/movie/nested" in calls
        count = len(calls)
        for invalid in ("0" * 64, "/private/movie/"):
            await ws.send_json_auto_id({**request, "folder_id": invalid})
            assert not (await ws.receive_json())["success"]
        assert len(calls) == count
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_folder_mismatch_and_unavailable_location_are_errors(hass, hass_ws_client):
    """Reject receiver fallback to another folder and malformed directory identifiers."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_recording_locations",
              new_callable=AsyncMock, return_value=["/private/movie"]) as locations,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_recording_directory",
              new_callable=AsyncMock, return_value={"directory": "/different", "movies": [], "bookmarks": []}),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/recordings/folders", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(request.copy())
        folder_id = (await ws.receive_json())["result"]["folders"][0]["id"]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id, "folder_id": folder_id})
        assert (await ws.receive_json())["error"]["code"] == "recordings_error"
        locations.return_value = ["/private/../etc"]
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "folders_error"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("final_error", [False, True])
async def test_disabled_autotimer_management_http_flow(hass, hass_ws_client, aiohttp_server, hass_read_only_access_token, hass_standard_access_token, final_error):
    """Verify opt-in, authorization, fresh identities, field preservation and cleanup."""
    active = Element("timer", id="1", name="Active", match="Existing", enabled="yes", location="/private")
    rules = [active]
    writes = []
    alter_other_field = False

    async def listing(request):
        """Serve the authoritative XML rule list."""
        root = Element("autotimer", version="7")
        root.append(Element("defaults", id="-1"))
        root.extend(deepcopy(rules))
        return web.Response(body=tostring(root), content_type="application/xhtml+xml")

    async def settings(request):
        """Expose a supported plugin API version without private settings."""
        return web.Response(text="<e2settings><e2setting><e2settingname>api_version</e2settingname><e2settingvalue>1.3</e2settingvalue></e2setting></e2settings>")

    async def write(request):
        """Mutate only a disabled test rule and preserve unrequested fields."""
        writes.append(dict(request.query))
        ident = request.query.get("id")
        if request.path.endswith("remove"):
            rules[:] = [rule for rule in rules if rule.get("id") != ident]
        elif ident is None:
            rule = Element("timer", id="2", name=request.query["name"], match=request.query["match"], enabled="no", offset="2,3")
            SubElement(rule, "include", where="title").text = "Criteria"
            rules.append(rule)
        else:
            rule = next(rule for rule in rules if rule.get("id") == ident)
            rule.set("name", request.query["name"])
            rule.set("match", request.query["match"])
            if alter_other_field:
                rule.set("offset", "9,9")
                if final_error:
                    return web.Response(text="<e2simplexmlresult><e2state>False</e2state></e2simplexmlresult>")
        return web.Response(text="<e2simplexmlresult><e2state>True</e2state></e2simplexmlresult>")

    app = web.Application()
    app.router.add_get("/autotimer", listing)
    app.router.add_get("/autotimer/get", settings)
    app.router.add_get("/autotimer/edit", write)
    app.router.add_get("/autotimer/remove", write)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               new_callable=AsyncMock, return_value=ReceiverData((), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client(access_token=hass_standard_access_token)
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/autotimer/manage", "entry_id": entry.entry_id,
                   "action": "create", "name": "New", "match": "Match", "confirm": True}
        listing_request = {"type": f"{DOMAIN}/autotimer/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "autotimer_unavailable"
        hass.config_entries.async_update_entry(entry, options={"enable_autotimer_management": True})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "autotimer_unavailable"
        assert writes == []
        hass.config_entries.async_update_entry(entry, options={
            "enable_autotimer_management": True, "accept_autotimer_vps_risk": True,
        })
        await readonly.send_json_auto_id(request.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "name": "%26"})
        assert (await ws.receive_json())["error"]["code"] == "invalid_rule"
        assert writes == []
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["success"]
        await ws.send_json_auto_id(listing_request.copy())
        result = (await ws.receive_json())["result"]
        assert result["api_version"] == "1.3" and not result["activation_available"]
        assert "/private" not in str(result)
        assert "token" not in result["rules"][0]
        active_token = _token(hass.data[DOMAIN][entry.entry_id], rule_fingerprint(active))
        await ws.send_json_auto_id({**request, "action": "delete", "token": active_token})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_changed"
        token = result["rules"][1]["token"]
        assert not result["rules"][1]["has_other_settings"]
        await readonly.send_json_auto_id(listing_request.copy())
        assert "token" not in str((await readonly.receive_json())["result"]["rules"])
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "autotimer_exists"
        edit = {**request, "action": "edit", "token": token, "name": "Renamed", "match": "Changed"}
        rules[1].set("match", "Externally changed")
        await ws.send_json_auto_id(edit.copy())
        assert (await ws.receive_json())["error"]["code"] == "autotimer_changed"
        rules[1].set("match", "Match")
        rules[1].set("always_zap", "1")
        unsafe_token = _token(hass.data[DOMAIN][entry.entry_id], rule_fingerprint(rules[1]))
        await ws.send_json_auto_id({**edit, "token": unsafe_token})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_unavailable"
        del rules[1].attrib["always_zap"]
        await ws.send_json_auto_id(edit.copy())
        assert (await ws.receive_json())["success"]
        assert rules[1].get("offset") == "2,3"
        assert rules[1].findtext("include") == "Criteria"
        await ws.send_json_auto_id(listing_request.copy())
        token = (await ws.receive_json())["result"]["rules"][1]["token"]
        await ws.send_json_auto_id({**request, "action": "delete", "token": token})
        assert (await ws.receive_json())["success"] and rules == [active]
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["success"]
        await ws.send_json_auto_id(listing_request.copy())
        token = (await ws.receive_json())["result"]["rules"][1]["token"]
        alter_other_field = True
        await ws.send_json_auto_id({**edit, "token": token})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_uncertain"
        count = len(writes)
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "autotimer_uncertain"
        assert len(writes) == count
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_active_autotimer_actions_and_extended_settings(hass, hass_ws_client, aiohttp_server, hass_read_only_access_token, hass_standard_access_token):
    """Require independent opt-ins and preserve visible criteria on edit and toggle."""
    rules = [Element("timer", id="1", name="Original", match="Series", enabled="yes",
                     location="/private", offset="2,3", overrideAlternatives="1")]
    SubElement(rules[0], "include", where="title").text = "Filter"
    writes = []
    corrupt_next = False
    default_offset = "1,1"

    async def listing(_request):
        root = Element("autotimer", version="7")
        root.append(Element("defaults", id="-1", offset=default_offset))
        root.extend(deepcopy(rules))
        return web.Response(body=tostring(root))

    async def settings(_request):
        return web.Response(text="<e2settings><e2setting><e2settingname>api_version</e2settingname><e2settingvalue>1.3</e2settingvalue></e2setting></e2settings>")

    async def write(request):
        nonlocal corrupt_next, default_offset
        params = dict(request.query)
        writes.append(params)
        if "id" not in params:
            rules.append(Element("timer", id="2", name=params["name"], match=params["match"],
                                 enabled="yes" if params["enabled"] == "1" else "no"))
        else:
            rule = next(rule for rule in rules if rule.get("id") == params["id"])
            for key in ("name", "match"):
                if key in params:
                    rule.set(key, params[key])
            if "enabled" in params:
                rule.set("enabled", "yes" if params["enabled"] == "1" else "no")
            if corrupt_next:
                default_offset = "9,9"
        return web.Response(text="<e2simplexmlresult><e2state>True</e2state></e2simplexmlresult>")

    app = web.Application()
    app.router.add_get("/autotimer", listing)
    app.router.add_get("/autotimer/get", settings)
    app.router.add_get("/autotimer/edit", write)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
                            options={"enable_autotimer_management": True, "accept_autotimer_vps_risk": True})
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               new_callable=AsyncMock, return_value=ReceiverData((), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client(access_token=hass_standard_access_token)
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        list_request = {"type": f"{DOMAIN}/autotimer/list", "entry_id": entry.entry_id}
        base = {"type": f"{DOMAIN}/autotimer/manage", "entry_id": entry.entry_id, "confirm": True}
        active_token = _token(hass.data[DOMAIN][entry.entry_id], rule_fingerprint(rules[0]))
        edit = {**base, "action": "edit", "token": active_token, "name": "Renamed", "match": "New match"}
        await ws.send_json_auto_id(edit.copy())
        assert (await ws.receive_json())["error"]["code"] == "autotimer_unavailable"
        assert not writes
        hass.config_entries.async_update_entry(entry, options={
            "enable_autotimer_management": True, "enable_autotimer_activation": True,
            "accept_autotimer_vps_risk": True,
        })
        await readonly.send_json_auto_id(edit.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id({**edit, "confirm": False})
        assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id(list_request.copy())
        item = (await ws.receive_json())["result"]["rules"][0]
        assert item["edit_available"] and item["toggle_available"] and not item["delete_available"]
        assert "/private" not in str(item)
        await ws.send_json_auto_id(edit.copy())
        assert (await ws.receive_json())["success"]
        assert writes[-1] == {"id": "1", "name": "Renamed", "match": "New match"}
        assert rules[0].get("enabled") == "yes" and rules[0].get("location") == "/private"
        assert rules[0].findtext("include") == "Filter" and rules[0].get("offset") == "2,3"
        await ws.send_json_auto_id({**base, "action": "toggle", "token": active_token})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_changed"
        await ws.send_json_auto_id(list_request.copy())
        token = (await ws.receive_json())["result"]["rules"][0]["token"]
        await ws.send_json_auto_id({**base, "action": "toggle", "token": token})
        assert (await ws.receive_json())["success"] and rules[0].get("enabled") == "no"
        assert writes[-1] == {"id": "1", "enabled": "0"}
        await ws.send_json_auto_id(list_request.copy())
        token = (await ws.receive_json())["result"]["rules"][0]["token"]
        await ws.send_json_auto_id({**base, "action": "toggle", "token": token})
        assert (await ws.receive_json())["success"] and rules[0].get("enabled") == "yes"
        assert writes[-1] == {"id": "1", "enabled": "1"}
        await ws.send_json_auto_id({**base, "action": "create", "name": "New", "match": "New series", "enabled": True})
        assert (await ws.receive_json())["success"] and rules[1].get("enabled") == "yes"
        hass.config_entries.async_update_entry(entry, options={
            "enable_autotimer_activation": True, "accept_autotimer_vps_risk": True,
        })
        await ws.send_json_auto_id({**base, "action": "create", "name": "Disabled", "match": "Other"})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_unavailable"
        await ws.send_json_auto_id(list_request.copy())
        assert not (await ws.receive_json())["result"]["management_available"]
        hass.config_entries.async_update_entry(entry, options={
            "enable_autotimer_management": True, "enable_autotimer_activation": True,
            "accept_autotimer_vps_risk": True,
        })
        rules[0].set("always_zap", "1")
        await ws.send_json_auto_id(list_request.copy())
        result = (await ws.receive_json())["result"]
        assert not result["rules"][0]["edit_available"] and not result["rules"][0]["toggle_available"]
        assert "token" not in result["rules"][0] and not result["compatible"]
        token = _token(hass.data[DOMAIN][entry.entry_id], rule_fingerprint(rules[0]))
        count = len(writes)
        await ws.send_json_auto_id({**base, "action": "toggle", "token": token})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_unavailable"
        assert len(writes) == count
        del rules[0].attrib["always_zap"]
        await ws.send_json_auto_id(list_request.copy())
        token = (await ws.receive_json())["result"]["rules"][0]["token"]
        corrupt_next = True
        await ws.send_json_auto_id({**base, "action": "toggle", "token": token})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_uncertain"
        await ws.send_json_auto_id(list_request.copy())
        assert (await ws.receive_json())["result"]["uncertain"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("raw", [
    b"<html>not an API</html>",
    b'<!DOCTYPE autotimer [<!ENTITY x "expanded">]><autotimer version="7">&x;</autotimer>',
    b'<autotimer version="7"><timer id="1" enabled="maybe"/></autotimer>',
    b'<autotimer version="7"><timer id="1" name="a" match="b" enabled="no"/><timer id="1" name="c" match="d" enabled="no"/></autotimer>',
])
def test_autotimer_rejects_malformed_and_entity_xml(raw):
    """Do not treat HTML, duplicate IDs, unknown state or entity XML as valid rules."""
    with pytest.raises(InvalidResponse):
        parse_rules(raw)


def test_autotimer_metadata_omits_destinations_and_preserves_filters():
    """Expose useful criteria and flag settings that the limited editor cannot change."""
    _, rules = parse_rules(b'<autotimer version="7"><timer id="1" name="A" match="B" enabled="no" destination="/private" from="20:00"><include where="dayofweek">weekend</include><e2service>private-ref</e2service></timer></autotimer>')
    result = public_rule(rules[0])
    assert result["criteria"] == {}
    assert result["time_range"] == {"status": "unknown"}
    assert result["channel_filters"] == [{"kind": "service", "status": "unresolved", "name": None}]
    assert result["filters"] == [{"kind": "include", "field": "dayofweek", "value": "weekend"}]
    assert result["service_count"] == 1 and result["has_other_settings"]
    assert "/private" not in str(result) and "private-ref" not in str(result)
    original = rule_fingerprint(rules[0])
    rules[0].find("include").text = " weekend"
    assert rule_fingerprint(rules[0]) != original


@pytest.mark.parametrize(("attributes", "expected"), [
    ("", {"status": "none"}),
    ('from="20:05" to="21:30"', {"status": "known", "start": "20:05", "end": "21:30"}),
    ('from="20:05"', {"status": "unknown"}),
    ('from="24:05" to="21:30"', {"status": "unknown"}),
])
def test_autotimer_time_range_states(attributes, expected):
    """Distinguish no time criterion from valid and incomplete or invalid ranges."""
    _, rules = parse_rules(
        f'<autotimer version="7"><timer id="1" name="A" match="B" enabled="no" {attributes}/></autotimer>'.encode()
    )
    assert public_rule(rules[0])["time_range"] == expected


@pytest.mark.asyncio
async def test_autotimer_list_resolves_only_exact_channel_and_bouquet_names(hass, hass_ws_client, aiohttp_server):
    """Resolve nested references to names without exposing references or guessing."""
    bouquet_kinds = []

    async def listing(request):
        return web.Response(
            text=(
                '<autotimer version="7"><timer id="1" name="A" match="B" enabled="yes" from="19:30" to="20:45">'
                '<e2service><e2servicereference>channel-ref</e2servicereference><e2servicename/></e2service>'
                '<e2service><e2servicereference>missing-ref</e2servicereference><e2servicename/></e2service>'
                '<e2service><e2servicename/></e2service>'
                '<bouquet><e2servicereference>bouquet-ref</e2servicereference><e2servicename/></bouquet>'
                '</timer></autotimer>'
            ),
            content_type="application/xhtml+xml",
        )

    async def settings(request):
        return web.Response(text="<e2settings/>", content_type="application/xhtml+xml")

    async def bouquets(request):
        kind = request.query["stype"]
        bouquet_kinds.append(kind)
        if kind == "radio":
            return web.Response(status=500)
        return web.json_response({
            "bouquets": [["bouquet-ref", "Favorites"]],
        })

    async def services(request):
        assert request.query["sRef"] == "bouquet-ref"
        return web.json_response({"services": [{"servicereference": "channel-ref", "servicename": "Example TV"}]})

    app = web.Application()
    app.router.add_get("/autotimer", listing)
    app.router.add_get("/autotimer/get", settings)
    app.router.add_get("/api/bouquets", bouquets)
    app.router.add_get("/api/getservices", services)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={CONF_INCLUDE_RADIO: False},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
               new_callable=AsyncMock, return_value=ReceiverData((), ())):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/autotimer/list", "entry_id": entry.entry_id})
        result = (await ws.receive_json())["result"]["rules"][0]
        assert result["time_range"] == {"status": "known", "start": "19:30", "end": "20:45"}
        assert result["channel_filters"] == [
            {"kind": "service", "status": "resolved", "name": "Example TV"},
            {"kind": "service", "status": "unresolved", "name": None},
            {"kind": "service", "status": "missing_reference", "name": None},
            {"kind": "bouquet", "status": "resolved", "name": "Favorites"},
        ]
        assert bouquet_kinds == ["tv"]
        assert "channel-ref" not in str(result) and "missing-ref" not in str(result) and "bouquet-ref" not in str(result)
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "expected"), [(401, AuthenticationError), (404, ResponseError)])
async def test_autotimer_client_reports_authentication_and_missing_plugin(aiohttp_client, status, expected):
    """Distinguish rejected credentials and absent plugin endpoints from empty rules."""
    async def unavailable(request):
        """Return a representative plugin transport error."""
        return web.Response(status=status)

    app = web.Application()
    app.router.add_get("/autotimer", unavailable)
    http = await aiohttp_client(app)
    client = OpenWebifClient(http.session, scheme="http", host="127.0.0.1", port=http.server.port)
    with pytest.raises(expected):
        await client.async_autotimer_request()


@pytest.mark.asyncio
async def test_autotimer_token_check_reuses_snapshot_fingerprints(hass, hass_ws_client):
    """Check all rule tokens against the already fingerprinted fresh snapshot."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={"enable_autotimer_management": True, "accept_autotimer_vps_risk": True},
    )
    entry.add_to_hass(hass)
    rules = (b'<autotimer version="7">'
             b'<defaults id="-1"/>'
             b'<timer id="1" name="First" match="A" enabled="no"/>'
             b'<timer id="2" name="Second" match="B" enabled="no"/>'
             b'</autotimer>')
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_autotimer_request",
              side_effect=lambda path="": b"<e2settings><e2setting><e2settingname>api_version</e2settingname><e2settingvalue>1.3</e2settingvalue></e2setting></e2settings>" if path else rules),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_write_autotimer") as write,
        patch("custom_components.vuplus_manager.websocket_autotimer.rule_fingerprint",
              wraps=rule_fingerprint) as fingerprint,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/autotimer/manage", "entry_id": entry.entry_id,
                                    "action": "delete", "token": "0" * 64, "confirm": True})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_changed"
        assert fingerprint.call_count == 3  # Two rules and the configuration defaults.
        write.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_autotimer_unavailable_is_not_an_empty_rule_list(hass, hass_ws_client):
    """Return an explicit unavailable response without affecting the recording snapshot."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_autotimer_request",
              new_callable=AsyncMock, return_value=b"<html>not installed</html>"),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/autotimer/list", "entry_id": entry.entry_id})
        assert (await ws.receive_json())["error"]["code"] == "autotimer_unavailable"
        await ws.send_json_auto_id({"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id})
        assert (await ws.receive_json())["result"]["recordings"] == []
        assert await hass.config_entries.async_unload(entry.entry_id)
