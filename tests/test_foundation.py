"""Tests for configuration and Home Assistant lifecycle."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vuplus_manager.client import AuthenticationError, ConnectionError
from custom_components.vuplus_manager.const import CONF_SCHEME, DOMAIN
from custom_components.vuplus_manager.models import ReceiverData

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def enable_custom_integrations(enable_custom_integrations):
    """Allow the custom integration to load in HA tests."""
    return enable_custom_integrations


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
