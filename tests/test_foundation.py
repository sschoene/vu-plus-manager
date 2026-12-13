"""Tests for configuration and Home Assistant lifecycle."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant import config_entries
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.auth.models import Group
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.translation import async_get_translations
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser

from custom_components.vuplus_manager.client import AuthenticationError, ConnectionError, OpenWebifError
from custom_components.vuplus_manager.const import CONF_INCLUDE_RADIO, CONF_SCHEME, DOMAIN
from custom_components.vuplus_manager.models import ReceiverData
from custom_components.vuplus_manager.websocket_auth import can_control_receiver

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    """Allow the custom integration to load in HA tests."""
    return enable_custom_integrations


@pytest.mark.asyncio
async def test_receiver_control_requires_active_global_ha_control(hass, local_auth, hass_read_only_user):
    """Reject missing, inactive, read-only and unprivileged users."""
    group = await hass.auth.async_get_group(GROUP_ID_USER)
    partial = Group(name="Partial", policy={"entities": {"entity_ids": {"sensor.example": {"control": True}}}})
    for user, expected in (
        (None, False),
        (hass_read_only_user, False),
        (MockUser(groups=[]), False),
        (MockUser(groups=[partial]), False),
        (MockUser(groups=[group], is_active=False), False),
        (MockUser(groups=[group]), True),
    ):
        assert can_control_receiver(SimpleNamespace(user=user)) is expected


@pytest.mark.asyncio
async def test_config_translations_and_english_fallback(hass):
    """Load both config-flow languages and fall back to English."""
    for language, expected in (
        ("en", "Update credentials"),
        ("de", "Zugangsdaten erneuern"),
        ("fr", "Update credentials"),
    ):
        translations = await async_get_translations(hass, language, "config", {DOMAIN})
        assert translations[f"component.{DOMAIN}.config.step.reauth_confirm.title"] == expected
    translations = await async_get_translations(hass, "de", "options", {DOMAIN})
    assert "manuelle Timererstellung" in translations[
        f"component.{DOMAIN}.options.step.init.data.enable_timer_management"
    ]
    assert "Radio" in translations[
        f"component.{DOMAIN}.options.step.init.data.{CONF_INCLUDE_RADIO}"
    ]


@pytest.mark.asyncio
async def test_config_flow_validates_and_stores_connection(hass):
    """Create one entry only after a successful read-only probe."""
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        return_value=ReceiverData(timers=(), recordings=()),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={CONF_HOST: "receiver.local", CONF_SCHEME: "https", CONF_PORT: 443},
        )
        await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HOST] == "receiver.local"


@pytest.mark.asyncio
async def test_config_flow_reports_auth_failure(hass):
    """Show an authentication error without creating a config entry."""
    with patch(
        "custom_components.vuplus_manager.config_flow.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        side_effect=AuthenticationError("rejected"),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "invalid_auth"


@pytest.mark.asyncio
async def test_config_flow_rejects_host_with_userinfo(hass):
    """Reject hosts that could embed credentials or change the request target."""
    with patch(
        "custom_components.vuplus_manager.config_flow.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
    ) as snapshot:
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data={CONF_HOST: "user@receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"]["base"] == "invalid_config"
    snapshot.assert_not_awaited()


@pytest.mark.asyncio
async def test_reauthentication_updates_credentials(hass):
    """Replace credentials only after the receiver accepts them."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        return_value=ReceiverData(timers=(), recordings=()),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_REAUTH, "entry_id": entry.entry_id},
            data=entry.data,
        )
        assert result["step_id"] == "reauth_confirm"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_USERNAME: "user", CONF_PASSWORD: "new-password"}
        )
        await hass.async_block_till_done()
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_USERNAME] == "user"
    assert entry.data[CONF_PASSWORD] == "new-password"


@pytest.mark.asyncio
async def test_entry_setup_and_unload(hass):
    """Set up a snapshot and release state on unload."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        return_value=ReceiverData(timers=(), recordings=()),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        coordinator = hass.data[DOMAIN][entry.entry_id]
        assert coordinator.last_update_success
        assert coordinator.last_success is not None
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert entry.entry_id not in hass.data[DOMAIN]


@pytest.mark.asyncio
async def test_card_resource_survives_reload(hass, hass_client):
    """Serve the bundled card and keep it available after entry reload."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        return_value=ReceiverData(timers=(), recordings=()),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        resources = hass.data[LOVELACE_DATA].resources
        assert isinstance(resources, ResourceStorageCollection)
        entries = resources.async_items()
        assert sum(item["url"] == "/vuplus_manager/vuplus-manager-card.js" for item in entries) == 1
        client = await hass_client()
        response = await client.get("/vuplus_manager/vuplus-manager-card.js")
        assert response.status == 200
        assert 'customElements.define("vuplus-manager-card"' in await response.text()
        response = await client.get("/vuplus_manager/translations/de.js")
        assert response.status == 200
        assert "Receiver verbunden." in await response.text()
        response = await client.get("/vuplus_manager/translations/en.js")
        assert response.status == 200
        assert "export const english" in await response.text()
        response = await client.get("/vuplus_manager/card-editor.js")
        assert response.status == 200
        assert "export class VuPlusManagerCardEditor" in await response.text()
        response = await client.get("/vuplus_manager/epg-search-card.js")
        assert response.status == 200
        assert 'customElements.define("vuplus-search-card"' in await response.text()
        response = await client.get("/vuplus_manager/autotimer-panel.js")
        assert response.status == 200
        assert "export class AutoTimerPanel" in await response.text()
        response = await client.get("/vuplus_manager/card-layout.js")
        assert response.status == 200
        assert "export class CardLayout" in await response.text()
        response = await client.get("/vuplus_manager/program-timeline.js")
        assert response.status == 200
        assert "export class ProgramTimeline" in await response.text()
        response = await client.get("/vuplus_manager/movie-info.js")
        assert response.status == 200
        assert "export class MovieInfo" in await response.text()
        response = await client.get("/vuplus_manager/recording-playback.js")
        assert response.status == 200
        assert "export class RecordingPlayback" in await response.text()
        response = await client.get("/vuplus_manager/tmdb-logo.svg")
        assert response.status == 200
        assert "<svg" in await response.text()
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert sum(item["url"] == "/vuplus_manager/vuplus-manager-card.js" for item in resources.async_items()) == 1
        response = await client.get("/vuplus_manager/vuplus-manager-card.js")
        assert response.status == 200
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert any(item["url"] == "/vuplus_manager/vuplus-manager-card.js" for item in resources.async_items())
        assert await hass.config_entries.async_remove(entry.entry_id)
        assert not any(item["url"] == "/vuplus_manager/vuplus-manager-card.js" for item in resources.async_items())


@pytest.mark.asyncio
async def test_existing_card_resource_is_not_claimed_or_removed(hass):
    """Keep an existing user-managed resource, including its cache query."""
    assert await async_setup_component(hass, "lovelace", {})
    resources = hass.data[LOVELACE_DATA].resources
    assert isinstance(resources, ResourceStorageCollection)
    if not resources.loaded:
        await resources.async_load()
        resources.loaded = True
    item = await resources.async_create_item({
        "url": "/vuplus_manager/vuplus-manager-card.js?v=existing", "res_type": "module",
    })
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock, return_value=ReceiverData(timers=(), recordings=()),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        assert len(resources.async_items()) == 1
        assert await hass.config_entries.async_remove(entry.entry_id)
        assert resources.async_items() == [item]


@pytest.mark.asyncio
async def test_yaml_dashboard_resources_stay_user_managed(hass, caplog):
    """Warn rather than modifying YAML resources."""
    assert await async_setup_component(hass, "lovelace", {"lovelace": {"mode": "yaml"}})
    resources = hass.data[LOVELACE_DATA].resources
    before = list(resources.async_items())
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock, return_value=ReceiverData(timers=(), recordings=()),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        assert resources.async_items() == before
        assert "YAML-managed" in caplog.text


@pytest.mark.asyncio
async def test_status_marks_failed_refresh_stale(hass, hass_ws_client):
    """Keep the last successful time and expose errors without sensitive data."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        side_effect=[ReceiverData(timers=(), recordings=()), ConnectionError("offline")],
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        coordinator = hass.data[DOMAIN][entry.entry_id]
        last_success = coordinator.last_success
        await coordinator.async_refresh()
        websocket = await hass_ws_client()
        await websocket.send_json_auto_id({"type": f"{DOMAIN}/status", "entry_id": entry.entry_id})
        result = await websocket.receive_json()
        assert result["success"]
        assert result["result"]["stale"]
        assert not result["result"]["available"]
        assert result["result"]["last_success"] == last_success.isoformat()
        assert not result["result"]["capabilities"]["recording_delete"]["available"]
        assert "receiver.local" not in str(result)
        await websocket.send_json_auto_id({"type": f"{DOMAIN}/delete", "entry_id": entry.entry_id})
        assert not (await websocket.receive_json())["success"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_refresh_command_updates_the_coordinator_snapshot(hass, hass_ws_client):
    """Refresh receiver data before exposing the next timer snapshot."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    fresh_timer = {
        "name": "Fresh",
        "servicename": "Station",
        "begin": 100,
        "end": 200,
        "disabled": 0,
        "repeated": False,
    }
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        side_effect=[
            ReceiverData(timers=(), recordings=()),
            ReceiverData(timers=(fresh_timer,), recordings=()),
        ],
    ) as get_snapshot:
        assert await hass.config_entries.async_setup(entry.entry_id)
        websocket = await hass_ws_client()
        await websocket.send_json_auto_id({"type": f"{DOMAIN}/refresh", "entry_id": entry.entry_id})
        refreshed = await websocket.receive_json()
        assert refreshed["success"]
        assert refreshed["result"]["available"]
        assert not refreshed["result"]["stale"]
        assert get_snapshot.await_count == 2
        await websocket.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        timers = await websocket.receive_json()
        assert timers["result"]["total"] == 1
        assert timers["result"]["timers"][0]["title"] == "Fresh"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_search_exposes_fresh_and_stale_timer_state(hass, hass_ws_client):
    """Expose EPG results and never label stale timer data as current."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    timer = {"serviceref": "service:", "eit": 42, "disabled": 1}
    event = {
        "id": 42,
        "sref": "service:",
        "title": "Sendung",
        "begin_timestamp": 100,
        "duration_sec": 60,
    }
    with (
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
            new_callable=AsyncMock,
            side_effect=[ReceiverData(timers=(timer,), recordings=()), ConnectionError("offline")],
        ),
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
            new_callable=AsyncMock,
            return_value=(event,),
        ) as search,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        websocket = await hass_ws_client()
        request = {"type": f"{DOMAIN}/epg/search", "entry_id": entry.entry_id, "query": " F1 "}
        await websocket.send_json_auto_id(request.copy())
        result = await websocket.receive_json()
        assert result["success"]
        assert result["result"]["events"][0]["timer_status"] == "disabled"
        assert not result["result"]["timers_stale"]
        search.assert_awaited_once_with("F1")

        coordinator = hass.data[DOMAIN][entry.entry_id]
        await coordinator.async_refresh()
        await websocket.send_json_auto_id(request.copy())
        result = await websocket.receive_json()
        assert result["result"]["events"][0]["timer_status"] == "unknown"
        assert result["result"]["timers_stale"]
        await websocket.send_json_auto_id({"type": f"{DOMAIN}/status", "entry_id": entry.entry_id})
        result = await websocket.receive_json()
        assert result["result"]["capabilities"]["epg_search"]["available"]
        assert not result["result"]["capabilities"]["timer_create"]["available"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_search_reports_empty_and_invalid_responses(hass, hass_ws_client):
    """Distinguish a successful empty search from malformed receiver data."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
            new_callable=AsyncMock,
            return_value=ReceiverData(timers=(), recordings=()),
        ),
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
            new_callable=AsyncMock,
            side_effect=[(), ({"id": 42},)],
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        websocket = await hass_ws_client()
        request = {"type": f"{DOMAIN}/epg/search", "entry_id": entry.entry_id, "query": "F1"}
        await websocket.send_json_auto_id(request.copy())
        result = await websocket.receive_json()
        assert result["success"]
        assert result["result"]["events"] == []

        await websocket.send_json_auto_id(request.copy())
        result = await websocket.receive_json()
        assert not result["success"]
        assert result["error"]["code"] == "epg_error"

        await websocket.send_json_auto_id({**request, "query": "   "})
        result = await websocket.receive_json()
        assert not result["success"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_search_radio_switch_filters_results_and_timer_actions(hass, hass_ws_client, hass_standard_access_token):
    """Hide Radio results when disabled and never offer Radio timer creation."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={CONF_INCLUDE_RADIO: False, "enable_epg_timer_create": True},
    )
    entry.add_to_hass(hass)
    tv_event = {
        "id": 42, "sref": "tv-service:", "title": "TV", "begin_timestamp": 4102444800,
        "duration_sec": 3600,
    }
    radio_event = {
        "id": 43, "sref": "radio-service:", "title": "Radio", "begin_timestamp": 4102444800,
        "duration_sec": 3600,
    }
    with (
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
            new_callable=AsyncMock,
            return_value=ReceiverData(timers=(), recordings=()),
        ),
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
            new_callable=AsyncMock,
            return_value=(tv_event, radio_event),
        ),
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
            new_callable=AsyncMock,
            return_value=({"ref": "tv-bouquet:", "name": "TV"},),
        ) as bouquets,
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_get_services",
            new_callable=AsyncMock,
            return_value=({"servicereference": "tv-service:", "servicename": "TV"},),
        ),
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_create_epg_timer",
            new_callable=AsyncMock,
        ) as create,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        websocket = await hass_ws_client(access_token=hass_standard_access_token)
        search_request = {
            "type": f"{DOMAIN}/epg/search", "entry_id": entry.entry_id, "query": "news",
        }
        await websocket.send_json_auto_id(search_request)
        result = (await websocket.receive_json())["result"]
        assert [event["title"] for event in result["events"]] == ["TV"]
        assert result["events"][0]["timer_create_available"] is True
        assert result["timer_create_available"] is True
        hass.config_entries.async_update_entry(
            entry, options={CONF_INCLUDE_RADIO: True, "enable_epg_timer_create": True}
        )
        await websocket.send_json_auto_id(search_request.copy())
        result = (await websocket.receive_json())["result"]
        assert [event["title"] for event in result["events"]] == ["TV", "Radio"]
        assert result["events"][1]["timer_create_available"] is False

        hass.config_entries.async_update_entry(
            entry, options={CONF_INCLUDE_RADIO: False, "enable_epg_timer_create": True}
        )
        await websocket.send_json_auto_id({
            "type": f"{DOMAIN}/timer/create",
            "entry_id": entry.entry_id,
            "query": "news",
            "sref": "radio-service:",
            "event_id": 43,
            "begin_timestamp": 4102444800,
            "end_timestamp": 4102448400,
            "confirm": True,
        })
        rejection = await websocket.receive_json()
        assert rejection["error"]["code"] == "service_not_tv"
        assert all(call.args == ("tv",) for call in bouquets.await_args_list)
        create.assert_not_awaited()
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_search_fails_closed_when_tv_services_cannot_be_verified(hass, hass_ws_client):
    """Do not return unclassified EPG results when Radio is disabled."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={CONF_INCLUDE_RADIO: False},
    )
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
            new_callable=AsyncMock,
            return_value=ReceiverData(timers=(), recordings=()),
        ),
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_search_epg",
            new_callable=AsyncMock,
            return_value=({"id": 1, "sref": "unknown:", "title": "Unknown", "begin_timestamp": 1, "duration_sec": 60},),
        ),
        patch(
            "custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets",
            new_callable=AsyncMock,
            side_effect=ConnectionError("offline"),
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        websocket = await hass_ws_client()
        await websocket.send_json_auto_id({
            "type": f"{DOMAIN}/epg/search", "entry_id": entry.entry_id, "query": "unknown",
        })
        result = await websocket.receive_json()
        assert not result["success"]
        assert result["error"]["code"] == "epg_filter_failed"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_recordings_list_pagination_and_staleness(hass, hass_ws_client):
    """Return bounded filtered data and mark a failed refresh as stale."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    movies = (
        {"eventname": "First", "servicename": "S", "recordingtime": 100, "filename": "/secret/a.ts"},
        {"eventname": "Second", "servicename": "S", "recordingtime": 200, "filename": "/secret/b.ts"},
    )
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        side_effect=[ReceiverData(timers=(), recordings=movies), ConnectionError("offline")],
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        websocket = await hass_ws_client()
        request = {
            "type": f"{DOMAIN}/recordings/list",
            "entry_id": entry.entry_id,
            "service": "S",
            "limit": 1,
            "offset": 1,
        }
        await websocket.send_json_auto_id(request.copy())
        result = await websocket.receive_json()
        assert result["success"]
        assert result["result"]["total"] == 2
        assert result["result"]["recordings"][0]["title"] == "First"
        assert not result["result"]["stale"]
        assert "/secret/" not in str(result)

        coordinator = hass.data[DOMAIN][entry.entry_id]
        await coordinator.async_refresh()
        await websocket.send_json_auto_id(request.copy())
        result = await websocket.receive_json()
        assert result["result"]["stale"]
        await websocket.send_json_auto_id({**request, "limit": 101})
        assert not (await websocket.receive_json())["success"]
        await websocket.send_json_auto_id({"type": f"{DOMAIN}/recordings/delete", "entry_id": entry.entry_id})
        assert not (await websocket.receive_json())["success"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("management_enabled", [False, True])
async def test_recordings_list_reuses_parsed_metadata_for_services(hass, hass_ws_client, management_enabled):
    """Derive services from the same parsed views returned to the caller."""
    from custom_components.vuplus_manager.recordings import parse_recording

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={"enable_recording_delete": management_enabled},
    )
    entry.add_to_hass(hass)
    movies = (
        {"eventname": "First", "servicename": "Station A", "recordingtime": 100},
        {"eventname": "Second", "servicename": "Station B", "recordingtime": 200},
    )
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
              return_value=ReceiverData(timers=(), recordings=movies)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_recordings",
              return_value=movies),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_timers",
              return_value=()),
        patch("custom_components.vuplus_manager.websocket_api.parse_recording", wraps=parse_recording) as parse_list,
        patch("custom_components.vuplus_manager.websocket_recordings.parse_recording", wraps=parse_recording) as parse_actions,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id,
                                    "service": "Station A", "limit": 1})
        result = (await ws.receive_json())["result"]
        assert result["services"] == ["Station A", "Station B"]
        assert [item["title"] for item in result["recordings"]] == ["First"]
        assert parse_list.call_count + parse_actions.call_count == len(movies)
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_recordings_list_rejects_malformed_snapshot(hass, hass_ws_client):
    """Report malformed recording metadata instead of returning a partial list."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock,
        return_value=ReceiverData(timers=(), recordings=({"recordingtime": "invalid"},)),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        websocket = await hass_ws_client()
        await websocket.send_json_auto_id({"type": f"{DOMAIN}/recordings/list", "entry_id": entry.entry_id})
        result = await websocket.receive_json()
        assert not result["success"]
        assert result["error"]["code"] == "recordings_error"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_timer_list_returns_safe_paginated_snapshot_and_staleness(hass, hass_ws_client):
    """Show timer metadata without paths, and identify stale snapshots."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    timers = (
        {"name": "One", "servicename": "Channel", "begin": 100, "end": 200, "disabled": 0, "repeated": False, "filename": "/secret/a.ts"},
        {"name": "Two", "begin": 300, "end": 400, "disabled": 1, "repeated": 1, "dirname": "/secret"},
    )
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock, side_effect=[ReceiverData(timers=timers, recordings=()), ConnectionError("offline")],
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id, "offset": 1, "limit": 1}
        await ws.send_json_auto_id(request.copy())
        result = await ws.receive_json()
        assert result["success"]
        assert result["result"]["total"] == 2
        assert result["result"]["timers"][0]["title"] == "Two"
        assert result["result"]["timers"][0]["enabled"] is False
        assert result["result"]["timers"][0]["repeat"] == 1
        assert "/secret" not in str(result)
        assert not result["result"]["stale"]
        await hass.data[DOMAIN][entry.entry_id].async_refresh()
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["stale"]
        await ws.send_json_auto_id({**request, "limit": 101})
        assert not (await ws.receive_json())["success"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_timer_list_rejects_malformed_snapshot(hass, hass_ws_client):
    """Malformed timer metadata must not become a successful partial result."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with patch(
        "custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot",
        new_callable=AsyncMock, return_value=ReceiverData(timers=({"begin": "bad"},), recordings=()),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/timers/list", "entry_id": entry.entry_id})
        assert (await ws.receive_json())["error"]["code"] == "timers_error"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_manual_channel_list_validates_bouquet_without_loading_epg(hass, hass_ws_client):
    """Only return channels for receiver-supplied TV bouquets."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)) as services,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", new_callable=AsyncMock) as epg,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/epg/services", "entry_id": entry.entry_id, "bouquet": "bouquet:"}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["result"]["services"] == [{"ref": "service:", "name": "Station"}]
        await ws.send_json_auto_id({**request, "bouquet": "unknown:"})
        assert (await ws.receive_json())["error"]["code"] == "invalid_bouquet"
        services.assert_awaited_once_with("bouquet:")
        epg.assert_not_awaited()
        services.return_value = ({"servicereference": "service:", "servicename": "Station"},) * 2
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "services_error"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_radio_epg_browsing_is_read_only_and_enabled_by_default(hass, hass_ws_client):
    """Allow radio EPG reads by default but never expose radio timer creation."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={"enable_epg_timer_create": True},
    )
    entry.add_to_hass(hass)
    now = 4102444800
    event = {"id": 42, "sref": "radio-service:", "title": "Radio", "begin_timestamp": now, "duration_sec": 120}

    async def epg_window(_bouquet, start):
        return (event,) if start <= now < start + 7200 else ()

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, side_effect=lambda kind: [{"ref": f"{kind}:", "name": kind}]) as bouquets,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock, return_value=({"servicereference": "radio-service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", new_callable=AsyncMock, side_effect=epg_window),
        patch("custom_components.vuplus_manager.websocket_api.dt_util") as clock,
    ):
        clock.utcnow.return_value.timestamp.return_value = now
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/status", "entry_id": entry.entry_id})
        assert (await ws.receive_json())["result"]["radio_enabled"] is True
        await ws.send_json_auto_id({"type": f"{DOMAIN}/epg/bouquets", "entry_id": entry.entry_id, "kind": "radio"})
        assert (await ws.receive_json())["result"]["bouquets"] == [{"ref": "radio:", "name": "radio"}]
        request = {
            "type": f"{DOMAIN}/epg/browse", "entry_id": entry.entry_id,
            "kind": "radio", "bouquet": "radio:", "day_offset": 0,
        }
        await ws.send_json_auto_id(request)
        browse = (await ws.receive_json())["result"]
        assert [item["id"] for item in browse["events"]] == [42]
        assert browse["timer_create_available"] is False
        current_request = {**request, "type": f"{DOMAIN}/epg/current"}
        await ws.send_json_auto_id(current_request)
        current = (await ws.receive_json())["result"]
        assert current["programs"][0]["current"]["id"] == 42
        assert current["timer_create_available"] is False
        assert [awaited.args[0] for awaited in bouquets.await_args_list] == ["radio", "radio", "radio"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_radio_epg_requests_are_rejected_when_option_is_off(hass, hass_ws_client):
    """Enforce the per-entry radio preference on every EPG route."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80},
        options={CONF_INCLUDE_RADIO: False},
    )
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, return_value=[{"ref": "tv:", "name": "TV"}]) as bouquets,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock) as services,
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", new_callable=AsyncMock) as epg,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/status", "entry_id": entry.entry_id})
        assert (await ws.receive_json())["result"]["radio_enabled"] is False
        requests = (
            {"type": f"{DOMAIN}/epg/bouquets", "entry_id": entry.entry_id, "kind": "radio"},
            {"type": f"{DOMAIN}/epg/browse", "entry_id": entry.entry_id, "kind": "radio", "bouquet": "radio:", "day_offset": 0},
            {"type": f"{DOMAIN}/epg/current", "entry_id": entry.entry_id, "kind": "radio", "bouquet": "radio:", "day_offset": 0},
        )
        for request in requests:
            await ws.send_json_auto_id(request)
            assert (await ws.receive_json())["error"]["code"] == "radio_disabled"
        bouquets.assert_not_awaited()
        services.assert_not_awaited()
        epg.assert_not_awaited()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/epg/bouquets", "entry_id": entry.entry_id, "kind": "tv"})
        assert (await ws.receive_json())["result"]["bouquets"] == [{"ref": "tv:", "name": "TV"}]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_browsing_validates_bouquet_and_filters_window(hass, hass_ws_client):
    """Use receiver-provided bouquets, identify services and filter overlapping events."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    now = 4102444800
    event = {"id": 42, "sref": "service:", "title": "Test", "begin_timestamp": now - 60, "duration_sec": 120}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "Test"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", new_callable=AsyncMock, return_value=(event, {**event, "id": 43, "begin_timestamp": now + 7200})) as epg,
        patch("custom_components.vuplus_manager.websocket_api.dt_util") as clock,
    ):
        clock.utcnow.return_value.timestamp.return_value = now
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        await ws.send_json_auto_id({"type": f"{DOMAIN}/epg/bouquets", "entry_id": entry.entry_id, "kind": "tv"})
        assert (await ws.receive_json())["result"]["bouquets"] == [{"ref": "bouquet:", "name": "Test"}]
        request = {"type": f"{DOMAIN}/epg/browse", "entry_id": entry.entry_id, "kind": "tv", "bouquet": "bouquet:", "day_offset": 0}
        await ws.send_json_auto_id(request.copy())
        result = await ws.receive_json()
        assert result["success"]
        assert [item["id"] for item in result["result"]["events"]] == [42]
        assert result["result"]["events"][0]["timer_status"] == "none"
        assert result["result"]["services"] == [{"ref": "service:", "name": "Station"}]
        epg.assert_awaited_once_with("bouquet:", now)
        await ws.send_json_auto_id({**request, "day_offset": 1})
        future = await ws.receive_json()
        assert future["result"]["start"] == now + 86400
        assert future["result"]["events"] == []
        epg.assert_awaited_with("bouquet:", now + 86400)
        start = now + 2 * 86400
        epg.return_value = (
            {**event, "begin_timestamp": start - 60},
            {**event, "id": 43, "begin_timestamp": start + 7200},
        )
        await ws.send_json_auto_id({**request, "day_offset": 2})
        future = await ws.receive_json()
        assert future["success"]
        assert future["result"]["start"] == start
        assert future["result"]["end"] == start + 7200
        assert [item["id"] for item in future["result"]["events"]] == [42]
        epg.assert_awaited_with("bouquet:", start)
        await ws.send_json_auto_id({**request, "bouquet": "unknown:"})
        assert (await ws.receive_json())["error"]["code"] == "invalid_bouquet"
        assert epg.await_count == 3
        await ws.send_json_auto_id({**request, "day_offset": 6, "hour_offset": 22})
        future = await ws.receive_json()
        assert future["result"]["start"] == now + 6 * 86400 + 22 * 3600
        epg.assert_awaited_with("bouquet:", now + 6 * 86400 + 22 * 3600)
        for invalid in ({"day_offset": 7}, {"day_offset": True},
                        {"hour_offset": 1}, {"hour_offset": 24}, {"hour_offset": False}):
            await ws.send_json_auto_id({**request, **invalid})
            assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "kind": "satellite"})
        assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({"type": f"{DOMAIN}/status", "entry_id": entry.entry_id})
        capabilities = (await ws.receive_json())["result"]["capabilities"]
        assert capabilities["bouquets"]["available"]
        assert capabilities["timed_epg"]["available"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_browsing_rejects_unexpected_service_and_marks_stale(hass, hass_ws_client):
    """Do not show events outside the bouquet or claim stale timer state is current."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    now = 4102444800
    event = {"id": 42, "sref": "service:", "title": "Test", "begin_timestamp": now, "duration_sec": 120}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "Test"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", new_callable=AsyncMock, side_effect=[({**event, "sref": "other:"},), (event,)]),
        patch("custom_components.vuplus_manager.websocket_api.dt_util") as clock,
    ):
        clock.utcnow.return_value.timestamp.return_value = now
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/epg/browse", "entry_id": entry.entry_id, "kind": "tv", "bouquet": "bouquet:", "day_offset": 0}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "browse_error"
        hass.data[DOMAIN][entry.entry_id].last_update_success = False
        await ws.send_json_auto_id(request.copy())
        result = await ws.receive_json()
        assert result["result"]["events"][0]["timer_status"] == "unknown"
        assert result["result"]["timers_stale"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_current_program_bounded_windows_and_freshness(hass, hass_ws_client, hass_read_only_access_token, hass_standard_access_token):
    """Find long-current successors using bounded windows without claiming completeness."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    now = 4102444800
    current = {"id": 42, "sref": "service:", "title": "Long", "begin_timestamp": now - 60, "duration_sec": 10860}
    following = {"id": 43, "sref": "service:", "title": "Next", "begin_timestamp": now + 10800, "duration_sec": 3600}

    async def window(_bouquet, start):
        end = start + 7200
        return tuple(e for e in (current, following) if e["begin_timestamp"] < end and e["begin_timestamp"] + e["duration_sec"] > start)

    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "Test"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock, return_value=(
            {"servicereference": "service:", "servicename": "Station"},
            {"servicereference": "empty:", "servicename": "Empty"},
        )),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", side_effect=window) as epg,
        patch("custom_components.vuplus_manager.websocket_api.dt_util") as clock,
    ):
        clock.utcnow.return_value.timestamp.return_value = now
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client(access_token=hass_read_only_access_token)
        request = {"type": f"{DOMAIN}/epg/current", "entry_id": entry.entry_id, "kind": "tv", "bouquet": "bouquet:", "day_offset": 0}
        await ws.send_json_auto_id(request.copy())
        response = await ws.receive_json()
        assert response["success"]
        result = response["result"]
        assert epg.await_count == 4
        assert result["start"] == now and result["end"] == now + 8 * 3600
        assert result["coverage"] == "bounded"
        assert not result["timer_create_available"]
        assert result["programs"][0]["current"]["id"] == 42
        assert result["programs"][0]["next"]["id"] == 43
        assert result["programs"][0]["next_status"] == "candidate"
        assert result["programs"][0]["current"]["timer_status"] == "none"
        assert result["programs"][1]["current_status"] == "incomplete"
        assert result["programs"][1]["next_status"] == "incomplete"
        hass.config_entries.async_update_entry(entry, options={"enable_epg_timer_create": True})
        await ws.send_json_auto_id(request.copy())
        assert not (await ws.receive_json())["result"]["timer_create_available"]
        admin = await hass_ws_client()
        await admin.send_json_auto_id(request.copy())
        assert (await admin.receive_json())["result"]["timer_create_available"]
        standard = await hass_ws_client(access_token=hass_standard_access_token)
        await standard.send_json_auto_id(request.copy())
        assert (await standard.receive_json())["result"]["timer_create_available"]
        await standard.send_json_auto_id({**request, "type": f"{DOMAIN}/epg/browse"})
        assert (await standard.receive_json())["result"]["timer_create_available"]
        coordinator = hass.data[DOMAIN][entry.entry_id]
        coordinator.last_update_success = False
        await ws.send_json_auto_id(request.copy())
        stale = (await ws.receive_json())["result"]
        assert stale["timers_stale"]
        assert stale["programs"][0]["current"]["timer_status"] == "unknown"
        epg.reset_mock()
        await ws.send_json_auto_id({**request, "day_offset": 6, "hour_offset": 22})
        edge = (await ws.receive_json())["result"]
        assert epg.await_count == 1
        assert edge["end"] - edge["start"] == 7200
        await ws.send_json_auto_id({**request, "bouquet": "unknown:"})
        assert (await ws.receive_json())["error"]["code"] == "invalid_bouquet"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_current_program_rejects_invalid_or_failed_windows(hass, hass_ws_client):
    """Fail explicitly rather than treating invalid or failed windows as empty."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    now = 4102444800
    invalid = {"id": 42, "sref": "other:", "title": "Other", "begin_timestamp": now, "duration_sec": 60}
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "Test"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", new_callable=AsyncMock, return_value=(invalid,)) as epg,
        patch("custom_components.vuplus_manager.websocket_api.dt_util") as clock,
    ):
        clock.utcnow.return_value.timestamp.return_value = now
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/epg/current", "entry_id": entry.entry_id, "kind": "tv", "bouquet": "bouquet:", "day_offset": 0}
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "browse_error"
        epg.return_value = ({**invalid, "sref": "service:", "begin_timestamp": now + 7200},)
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "browse_error"
        epg.return_value = ()
        epg.side_effect = [(), OpenWebifError("offline")]
        await ws.send_json_auto_id(request.copy())
        assert (await ws.receive_json())["error"]["code"] == "browse_error"
        await ws.send_json_auto_id({**request, "hour_offset": False})
        assert not (await ws.receive_json())["success"]
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_epg_recording_indicators_use_running_timer_and_freshness(hass, hass_ws_client):
    """Expose the same recording indication on both EPG window commands."""
    now = 4102444800
    event = {"id": 42, "sref": "service:", "title": "Live",
             "begin_timestamp": now - 60, "duration_sec": 3600}
    future = {"id": 43, "sref": "service:", "title": "Scheduled",
              "begin_timestamp": now + 3600, "duration_sec": 1800}
    timer = {"serviceref": "service:", "eit": 42, "begin": now - 120, "end": now + 3600,
             "state": 2, "disabled": 0, "justplay": 0, "cancelled": False, "repeated": 0}
    scheduled = {**timer, "eit": 43, "begin": now + 3500, "end": now + 5500, "state": 0}
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((timer, scheduled), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "TV"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", new_callable=AsyncMock, side_effect=lambda _bouquet, start: (event, future) if start == now else ()),
        patch("custom_components.vuplus_manager.websocket_api.dt_util") as clock,
    ):
        clock.utcnow.return_value.timestamp.return_value = now
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"entry_id": entry.entry_id, "kind": "tv", "bouquet": "bouquet:", "day_offset": 0}
        await ws.send_json_auto_id({**request, "type": f"{DOMAIN}/epg/browse"})
        browse_events = (await ws.receive_json())["result"]["events"]
        assert browse_events[0]["recording"] is True
        assert browse_events[0]["scheduled_recording"] is False
        assert browse_events[1]["recording"] is False
        assert browse_events[1]["scheduled_recording"] is True
        await ws.send_json_auto_id({**request, "type": f"{DOMAIN}/epg/current"})
        row = (await ws.receive_json())["result"]["programs"][0]
        assert row["current"]["recording"] is True
        assert row["events"][0]["recording"] is True
        assert row["next"]["scheduled_recording"] is True
        assert row["events"][1]["scheduled_recording"] is True
        hass.data[DOMAIN][entry.entry_id].last_update_success = False
        await ws.send_json_auto_id({**request, "type": f"{DOMAIN}/epg/browse"})
        stale = (await ws.receive_json())["result"]["events"]
        assert stale[0]["recording"] is None
        assert stale[1]["scheduled_recording"] is None
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_calendar_program_loads_six_hours_and_all_observations(hass, hass_ws_client):
    """Use absolute local times and keep all deduplicated observations at the range edge."""
    zone = ZoneInfo("Europe/Berlin")
    await hass.config.async_set_time_zone("Europe/Berlin")
    now = int(datetime(2026, 10, 24, 23, 0, tzinfo=zone).timestamp())
    start = int(datetime(2026, 10, 30, 22, 0, tzinfo=zone).timestamp())
    events = [
        {"id": index, "sref": "service:", "title": f"Event {index}",
         "begin_timestamp": start + (index - 1) * 3600, "duration_sec": 3600}
        for index in range(1, 7)
    ]
    events[1]["duration_sec"] = 7200

    async def window(_bouquet, begin):
        return tuple(event for event in events if event["begin_timestamp"] < begin + 7200
                     and event["begin_timestamp"] + event["duration_sec"] > begin)

    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "receiver.local", CONF_SCHEME: "http", CONF_PORT: 80})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_snapshot", new_callable=AsyncMock, return_value=ReceiverData((), ())),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquets", new_callable=AsyncMock, return_value=[{"ref": "bouquet:", "name": "Test"}]),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_services", new_callable=AsyncMock, return_value=({"servicereference": "service:", "servicename": "Station"},)),
        patch("custom_components.vuplus_manager.client.OpenWebifClient.async_get_bouquet_epg", side_effect=window) as epg,
        patch("custom_components.vuplus_manager.websocket_api.dt_util") as clock,
    ):
        clock.utcnow.return_value.timestamp.return_value = now
        assert await hass.config_entries.async_setup(entry.entry_id)
        ws = await hass_ws_client()
        request = {"type": f"{DOMAIN}/epg/current", "entry_id": entry.entry_id,
                   "kind": "tv", "bouquet": "bouquet:", "start_timestamp": start}
        await ws.send_json_auto_id(request)
        response = await ws.receive_json()
        assert response["success"]
        result = response["result"]
        assert (result["start"], result["end"]) == (start, start + 21600)
        assert [call.args[1] for call in epg.await_args_list] == [start, start + 7200, start + 14400]
        assert [event["id"] for event in result["programs"][0]["events"]] == list(range(1, 7))
        assert all(event["timer_status"] == "none" for event in result["programs"][0]["events"])
        hass.data[DOMAIN][entry.entry_id].last_update_success = False
        await ws.send_json_auto_id(request)
        stale = (await ws.receive_json())["result"]
        assert all(event["timer_status"] == "unknown" for event in stale["programs"][0]["events"])
        for invalid in (now - 3600, start + 3600, start + 86400, True, 0):
            await ws.send_json_auto_id({**request, "start_timestamp": invalid})
            assert not (await ws.receive_json())["success"]
        await ws.send_json_auto_id({**request, "day_offset": 0})
        assert not (await ws.receive_json())["success"]
        epg.side_effect = None
        epg.return_value = ()
        epg.reset_mock()
        await ws.send_json_auto_id({**request, "start_timestamp": "now"})
        current = (await ws.receive_json())["result"]
        assert (current["start"], current["end"]) == (now, now + 21600)
        assert epg.await_count == 3
        for fold in (0, 1):
            instant = int(datetime(2026, 10, 25, 2, 0, tzinfo=zone, fold=fold).timestamp())
            await ws.send_json_auto_id({**request, "start_timestamp": instant})
            result = await ws.receive_json()
            assert result["success"] and result["result"]["start"] == instant
            assert result["result"]["end"] == instant + 21600
        assert await hass.config_entries.async_unload(entry.entry_id)
