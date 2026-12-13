"""Verify recording identity, authorization and ordered destructive operations."""

from copy import deepcopy
from unittest.mock import AsyncMock, patch

from aiohttp import web
import pytest
from homeassistant.const import CONF_HOST, CONF_PORT
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vuplus_manager.client import ConnectionError
from custom_components.vuplus_manager.const import CONF_SCHEME, DOMAIN
from custom_components.vuplus_manager.models import InvalidResponse, ReceiverData
from custom_components.vuplus_manager.recordings import recording_identity, recording_action

pytest_plugins = "pytest_homeassistant_custom_component"
pytestmark = pytest.mark.enable_socket

MOVIE = {
    "filename": "/private/movie/test.ts",
    "serviceref": "1:0:0:0:0:0:0:0:0:0:/private/movie/test.ts",
    "eventname": "Disposable", "description": "Test", "servicename": "Station",
    "recordingtime": 100, "length": "0:01", "filesize": 1000,
}
TIMER = {
    "serviceref": "1:0:1:1:2:3:4:0:0:0:",
    "begin": 100, "end": 9999999999, "state": 2, "repeated": 0,
    "disabled": 0, "justplay": 0, "name": "Disposable",
    "filename": "/private/movie/test",
}


@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    """Enable this custom integration in the HA test harness."""
    return enable_custom_integrations


@pytest.mark.parametrize("changes", [
    {"filename": "/private/../test.ts"},
    {"filename": "/private/movie/different.ts"},
    {"serviceref": "1:0:0:0:0:0:0:0:0:0:/private/movie/test.ts%00"},
    {"recordingtime": True},
])
def test_invalid_recording_identity(changes):
    """Reject traversal, mismatched paths, double decoding and invalid timestamps."""
    with pytest.raises(InvalidResponse):
        recording_identity({**MOVIE, **changes})


def test_recording_timer_association():
    """Use exact receiver filenames, refuse recurring and unknown running timers."""
    assert recording_action(MOVIE, ())["action"] == "delete"
    assert recording_action(MOVIE, (TIMER,))["action"] == "stop_delete"
    for timer in (
        {**TIMER, "repeated": 1}, {**TIMER, "filename": None},
        {**TIMER, "state": 1}, {**TIMER, "justplay": 1},
        {**TIMER, "filename": MOVIE["filename"]},
        {**TIMER, "filename": "/private/movie/../movie/test"},
    ):
        assert recording_action(MOVIE, (timer,)) is None
    assert recording_action(MOVIE, (TIMER, TIMER)) is None
    assert recording_action(MOVIE, (TIMER, {**TIMER, "serviceref": TIMER["serviceref"] + ":"})) is None
    assert recording_action(MOVIE, ({**TIMER, "filename": "/private/movie/other"},))["action"] == "delete"


def test_recording_choices_skip_duplicate_or_incomplete_identities():
    """Only evaluate actions for unique references and paths, including cross-field duplicates."""
    from custom_components.vuplus_manager.websocket_recordings import recording_choices

    unique = {**MOVIE, "filename": "/private/movie/unique.ts",
              "serviceref": "1:0:0:0:0:0:0:0:0:0:/private/movie/unique.ts"}
    items = (
        MOVIE,
        {**MOVIE, "filename": "/private/movie/other.ts"},
        {**MOVIE, "serviceref": "different"},
        {"eventname": "Incomplete"},
        unique,
    )
    with patch("custom_components.vuplus_manager.websocket_recordings.recording_action",
               wraps=recording_action) as identify:
        choices = recording_choices(items, ())
    assert choices == [(unique, recording_action(unique, ()))]
    identify.assert_called_once_with(unique, ())


@pytest.mark.asyncio
async def test_native_playback_is_guarded_and_reports_only_verified_state(
    hass, hass_ws_client, aiohttp_server, hass_read_only_access_token,
):
    """Use a signed recording identity, verify the selected file and send fixed keys."""
    state = {"movies": [deepcopy(MOVIE)], "filename": "", "standby": False,
             "writes": [], "status_error": False, "verify_start": True}

    async def endpoint(request):
        if request.path == "/api/movielist":
            return web.json_response({"movies": state["movies"]})
        if request.path == "/api/timerlist":
            return web.json_response({"timers": []})
        if request.path == "/api/powerstate":
            return web.json_response({"result": True, "instandby": state["standby"]})
        if request.path == "/api/statusinfo":
            return web.json_response({} if state["status_error"] else {"currservice_filename": state["filename"]})
        if request.path == "/api/zap":
            assert request.query["sRef"] == MOVIE["serviceref"]
            state["writes"].append("start")
            if state["verify_start"]:
                state["filename"] = MOVIE["filename"]
            return web.json_response({"result": True})
        if request.path == "/api/remotecontrol":
            code = request.query["command"]
            state["writes"].append(code)
            if code == "128":
                state["filename"] = ""
            return web.json_response({"result": True})
        raise AssertionError(request.path)

    app = web.Application()
    app.router.add_get("/api/{endpoint}", endpoint)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={"enable_recording_playback": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    try:
        ws = await hass_ws_client()
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        listing = {"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        recording = (await ws.receive_json())["result"]["recordings"][0]
        assert recording["playback_active"] is False
        assert "/private" not in str(recording)
        request = {"type": f"{DOMAIN}/recordings/playback", "entry_id": entry.entry_id,
                   "action": "start", "token": recording["playback_token"], "confirm": True}
        await readonly.send_json_auto_id(listing.copy())
        assert "playback_token" not in str((await readonly.receive_json())["result"])
        await readonly.send_json_auto_id(request.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id({**request, "confirm": False})
        assert not (await ws.receive_json())["success"]
        hass.config_entries.async_update_entry(entry, options={})
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "playback_unavailable"
        hass.config_entries.async_update_entry(entry, options={"enable_recording_playback": True})
        state["standby"] = True
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "playback_standby"
        state["standby"] = False
        state["filename"] = "/private/movie/other.ts"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "playback_in_use"
        state["filename"] = ""
        state["movies"].append(deepcopy(MOVIE))
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "playback_changed"
        state["movies"].pop()
        assert state["writes"] == []
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"] == {"outcome": "selected", "same_recording": True}
        await ws.send_json_auto_id(listing.copy())
        assert (await ws.receive_json())["result"]["recordings"][0]["playback_active"] is True
        for action, code in (("pause", "119"), ("resume", "207"), ("stop", "128")):
            await ws.send_json_auto_id({**request, "action": action})
            result = (await ws.receive_json())["result"]
            assert result == {"outcome": "command_sent", "same_recording": action != "stop"}
            assert state["writes"][-1] == code
        await ws.send_json_auto_id({**request, "action": "pause"})
        assert (await ws.receive_json())["error"]["code"] == "playback_changed"
        assert state["writes"] == ["start", "119", "207", "128"]

        state["status_error"] = True
        await ws.send_json_auto_id(listing.copy())
        result = (await ws.receive_json())["result"]
        assert result["playback_status_error"] is True
        assert "playback_token" not in result["recordings"][0]
        state["status_error"] = False
        state["verify_start"] = False
        with patch("custom_components.vuplus_manager.websocket_recordings.asyncio.sleep"):
            await ws.send_json_auto_id(request.copy())
            assert (await ws.receive_json())["error"]["code"] == "playback_uncertain"
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "playback_unavailable"
        assert state["writes"] == ["start", "119", "207", "128", "start"]
    finally:
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_standalone_stop_keeps_recording(hass, hass_ws_client, aiohttp_server, hass_read_only_access_token):
    """Only the independently enabled stop token stops one timer without deleting its file."""
    movies, timers, writes = [deepcopy(MOVIE)], [deepcopy(TIMER)], []

    async def endpoint(request):
        if request.path == "/api/movielist":
            return web.json_response({"movies": movies})
        if request.path == "/api/timerlist":
            return web.json_response({"timers": timers})
        if request.path == "/api/timerdelete":
            writes.append("stop")
            assert request.query["sRef"] == TIMER["serviceref"]
            timers.clear()
            return web.json_response({"result": True, "message": "Stopped"})
        if request.path == "/api/moviedelete":
            writes.append("delete")
            raise AssertionError("Standalone stop must not delete the file")
        raise AssertionError(request.path)

    app = web.Application()
    app.router.add_get("/api/{endpoint}", endpoint)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port},
        options={"enable_recording_stop_delete": True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    try:
        ws = await hass_ws_client()
        readonly = await hass_ws_client(access_token=hass_read_only_access_token)
        listing = {"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        first = (await ws.receive_json())["result"]["recordings"][0]
        assert "action_token" in first and "stop_token" not in first
        hass.config_entries.async_update_entry(entry, options={"enable_recording_stop": True})
        await ws.send_json_auto_id(listing.copy())
        recording = (await ws.receive_json())["result"]["recordings"][0]
        assert "action_token" not in recording and "stop_token" in recording
        assert "/private" not in str(recording)
        request = {"type": f"{DOMAIN}/recordings/manage", "entry_id": entry.entry_id,
                   "action": "stop", "token": recording["stop_token"], "confirm": True}
        await readonly.send_json_auto_id(listing.copy())
        assert "stop_token" not in str((await readonly.receive_json())["result"])
        await readonly.send_json_auto_id(request.copy())
        assert not (await readonly.receive_json())["success"]
        await ws.send_json_auto_id({**request, "token": first["action_token"]})
        assert (await ws.receive_json())["error"]["code"] == "recording_changed"
        timers[0]["repeated"] = 1
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "recording_changed"
        timers[0]["repeated"] = 0
        assert writes == []
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["outcome"] == "stopped"
        assert writes == ["stop"] and movies == [MOVIE]
        await ws.send_json_auto_id(request.copy())
        assert not (await ws.receive_json())["success"]
    finally:
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("running", [False, True])
@pytest.mark.parametrize("retained_success", [False, True])
async def test_recording_actions_http(hass, hass_ws_client, aiohttp_server, hass_read_only_access_token, hass_standard_access_token, running, retained_success):
    """Verify opt-in, no paths, confirmation, stale identity and stop-before-delete."""
    movies = [deepcopy(MOVIE)]
    timers = [deepcopy(TIMER)] if running else []
    writes = []
    fail_delete = False

    async def movie_list(request):
        """Return current receiver movie data."""
        return web.json_response({"movies": movies, "directory": "/private/movie"})

    async def timer_list(request):
        """Return fresh running timers."""
        return web.json_response({"timers": timers})

    async def stop(request):
        """Remove only the selected timer unless simulating a failed stop."""
        writes.append("stop")
        assert request.query["sRef"] == TIMER["serviceref"]
        timers.clear()
        return web.json_response({"result": True, "message": "Stopped"})

    async def delete(request):
        """Simulate receiver-managed deletion without a force flag."""
        writes.append("delete")
        assert dict(request.query) == {"sRef": MOVIE["serviceref"]}
        assert not timers
        if not fail_delete:
            movies.clear()
        return web.json_response({"result": not fail_delete or retained_success, "message": "Delete result"})

    app = web.Application()
    app.router.add_get("/api/movielist", movie_list)
    app.router.add_get("/api/timerlist", timer_list)
    app.router.add_get("/api/timerdelete", stop)
    app.router.add_get("/api/moviedelete", delete)
    server = await aiohttp_server(app)
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "127.0.0.1", CONF_SCHEME: "http", CONF_PORT: server.port})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    ws = await hass_ws_client(access_token=hass_standard_access_token)
    readonly = await hass_ws_client(access_token=hass_read_only_access_token)
    listing = {"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id}
    request = {"type": f"{DOMAIN}/recordings/manage", "entry_id": entry.entry_id,
               "action": "stop_delete" if running else "delete", "token": "0" * 64, "confirm": True}
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if running:
        coordinator.recording_folders["f" * 64] = "/private/movie"
        listing["folder_id"] = request["folder_id"] = "f" * 64
    await ws.send_json_auto_id(listing.copy())
    assert "action_token" not in str((await ws.receive_json())["result"])
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["error"]["code"] == "recording_unavailable"
    hass.config_entries.async_update_entry(entry, options={
        "enable_recording_delete": not running, "enable_recording_stop_delete": running,
    })
    await ws.send_json_auto_id(listing.copy())
    result = (await ws.receive_json())["result"]
    assert "/private" not in str(result) and "1:0:" not in str(result)
    token = result["recordings"][0]["action_token"]
    request["token"] = token
    await readonly.send_json_auto_id(listing.copy())
    assert "action_token" not in str((await readonly.receive_json())["result"])
    await readonly.send_json_auto_id(request.copy())
    assert not (await readonly.receive_json())["success"]
    await ws.send_json_auto_id({**request, "confirm": False})
    assert not (await ws.receive_json())["success"]
    coordinator.last_update_success = False
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["error"]["code"] == "recording_stale"
    coordinator.last_update_success = True
    await ws.send_json_auto_id({**request, "folder_id": "0" * 64})
    assert (await ws.receive_json())["error"]["code"] == "recording_check_failed"
    if running:
        timers[0]["repeated"] = 127
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "recording_changed"
        timers[0]["repeated"] = 0
    movies[0]["eventname"] = "Externally renamed"
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["error"]["code"] == "recording_changed"
    movies[0]["eventname"] = MOVIE["eventname"]
    movies.append(deepcopy(MOVIE))
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["error"]["code"] == "recording_changed"
    movies.pop()
    assert writes == []
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["result"]["outcome"] == "deleted"
    assert writes == (["stop", "delete"] if running else ["delete"])
    await ws.send_json_auto_id(request.copy())
    assert not (await ws.receive_json())["success"]
    # A new isolated item tests uncertain write results and retry blocking.
    movies.append(deepcopy(MOVIE))
    movies[0]["recordingtime"] += 1
    if running:
        timers.append(deepcopy(TIMER))
    await ws.send_json_auto_id(listing.copy())
    request["token"] = (await ws.receive_json())["result"]["recordings"][0]["action_token"]
    fail_delete = True
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["error"]["code"] == ("recording_stopped_delete_failed" if running else "recording_uncertain")
    count = len(writes)
    await ws.send_json_auto_id(request.copy())
    assert (await ws.receive_json())["error"]["code"] == "recording_uncertain"
    assert len(writes) == count
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_uncertain_recurring_service_blocks_recording_stop(hass, hass_ws_client):
    """Do not stop a recording on a service with an uncertain recurring timer."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_recording_stop_delete": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              return_value=ReceiverData((TIMER,), (MOVIE,))),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_recordings", return_value=(MOVIE,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", return_value=(TIMER,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state", new_callable=AsyncMock) as stop,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_delete_recording", new_callable=AsyncMock) as delete,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        listing = {"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id}
        await ws.send_json_auto_id(listing.copy())
        token = (await ws.receive_json())["result"]["recordings"][0]["action_token"]
        coordinator = hass.data[DOMAIN][entry.entry_id]
        coordinator.uncertain_recurring_services.add(TIMER["serviceref"].rstrip(":"))
        await ws.send_json_auto_id(listing.copy())
        assert "action_token" not in (await ws.receive_json())["result"]["recordings"][0]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/recordings/manage", "entry_id": entry.entry_id,
                                   "action": "stop_delete", "token": token, "confirm": True})
        assert (await ws.receive_json())["error"]["code"] == "recording_stop_uncertain"
        stop.assert_not_awaited()
        delete.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("timeout", [False, True])
async def test_unverified_stop_never_deletes(hass, hass_ws_client, timeout):
    """Block deletion when stop times out or the timer still runs after success."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
                            options={"enable_recording_stop_delete": True})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock,
              return_value=ReceiverData((TIMER,), (MOVIE,))),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_recordings", new_callable=AsyncMock,
              return_value=(MOVIE,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers", new_callable=AsyncMock,
              return_value=(TIMER,)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_change_timer_state", new_callable=AsyncMock,
              side_effect=ConnectionError("Timed out") if timeout else None),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_delete_recording", new_callable=AsyncMock) as delete,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id})
        token = (await ws.receive_json())["result"]["recordings"][0]["action_token"]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/recordings/manage", "entry_id": entry.entry_id,
                                   "action": "stop_delete", "token": token, "confirm": True})
        assert (await ws.receive_json())["error"]["code"] == "recording_stop_uncertain"
        delete.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)
