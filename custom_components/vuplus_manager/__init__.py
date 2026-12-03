"""Vu+ Manager Home Assistant integration."""

from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .client import OpenWebifClient
from .const import CONF_SCHEME, DOMAIN
from .coordinator import VuPlusCoordinator
from .websocket_api import async_register_commands

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register integration-wide commands."""
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                "/vuplus_manager/vuplus-manager-card.js",
                str(Path(__file__).parent / "frontend" / "vuplus-manager-card.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/card-layout.js",
                str(Path(__file__).parent / "frontend" / "card-layout.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/program-timeline.js",
                str(Path(__file__).parent / "frontend" / "program-timeline.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/autotimer-panel.js",
                str(Path(__file__).parent / "frontend" / "autotimer-panel.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/translations/de.js",
                str(Path(__file__).parent / "frontend" / "translations" / "de.js"),
                False,
            ),
        ]
    )
    async_register_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Connect to the configured receiver and start polling."""
    client = OpenWebifClient(
        async_get_clientsession(hass),
        scheme=entry.data[CONF_SCHEME],
        host=entry.data[CONF_HOST],
        port=entry.data[CONF_PORT],
        username=entry.data.get(CONF_USERNAME, ""),
        password=entry.data.get(CONF_PASSWORD, ""),
    )
    coordinator = VuPlusCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    @callback
    def keep_polling() -> None:
        """Keep the coordinator active until the config entry is unloaded."""

    entry.async_on_unload(coordinator.async_add_listener(keep_polling))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Remove the receiver state when its config entry is unloaded."""
    hass.data[DOMAIN].pop(entry.entry_id, None)
    return True
