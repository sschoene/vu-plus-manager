"""Vu+ Manager Home Assistant integration."""

import logging
from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .client import OpenWebifClient
from .const import CONF_SCHEME, DOMAIN
from .coordinator import VuPlusCoordinator
from .websocket_api import async_register_commands

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_LOGGER = logging.getLogger(__name__)
_CARD_URL = "/vuplus_manager/vuplus-manager-card.js"
_RESOURCE_STORE = f"{DOMAIN}_card_resource"


async def _async_register_card_resource(hass: HomeAssistant) -> None:
    resources = hass.data[LOVELACE_DATA].resources
    if not isinstance(resources, ResourceStorageCollection):
        _LOGGER.warning("Dashboard resources are YAML-managed; register %s manually", _CARD_URL)
        return
    if not resources.loaded:
        await resources.async_load()
        resources.loaded = True
    for item in resources.async_items():
        if item["url"].split("?", 1)[0] == _CARD_URL:
            if item["type"] != "module":
                _LOGGER.error("Dashboard resource %s must be a JavaScript module", _CARD_URL)
            return
    item = await resources.async_create_item({"url": _CARD_URL, "res_type": "module"})
    await Store(hass, 1, _RESOURCE_STORE).async_save({"id": item["id"]})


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
                "/vuplus_manager/card-editor.js",
                str(Path(__file__).parent / "frontend" / "card-editor.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/epg-search-card.js",
                str(Path(__file__).parent / "frontend" / "epg-search-card.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/program-timeline.js",
                str(Path(__file__).parent / "frontend" / "program-timeline.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/movie-info.js",
                str(Path(__file__).parent / "frontend" / "movie-info.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/recording-playback.js",
                str(Path(__file__).parent / "frontend" / "recording-playback.js"),
                False,
            ),
            StaticPathConfig(
                "/vuplus_manager/tmdb-logo.svg",
                str(Path(__file__).parent / "frontend" / "tmdb-logo.svg"),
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
            StaticPathConfig(
                "/vuplus_manager/translations/en.js",
                str(Path(__file__).parent / "frontend" / "translations" / "en.js"),
                False,
            ),
        ]
    )
    async_register_commands(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Connect to the configured receiver and start polling."""
    await _async_register_card_resource(hass)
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


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove only the dashboard resource created by this integration."""
    store = Store(hass, 1, _RESOURCE_STORE)
    owner = await store.async_load()
    if owner is None:
        return
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace is None:
        _LOGGER.warning("Cannot remove the integration's dashboard resource because Lovelace is not loaded")
        return
    resources = lovelace.resources
    if not isinstance(resources, ResourceStorageCollection):
        _LOGGER.warning("Cannot remove the integration's dashboard resource while resources are YAML-managed")
        return
    if not resources.loaded:
        await resources.async_load()
        resources.loaded = True
    for item in resources.async_items():
        if item["id"] == owner["id"] and item["url"] == _CARD_URL:
            await resources.async_delete_item(item["id"])
            break
    await store.async_remove()
