"""Read-only status API; receiver mutations are intentionally unavailable."""

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import CAPABILITIES, DOMAIN
from .client import OpenWebifError
from .coordinator import VuPlusCoordinator
from .epg import parse_event
from .models import InvalidResponse
from .timers import match_timer_status


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/status", vol.Required("entry_id"): str}
)
@callback
def websocket_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Return freshness and capability status without credentials or paths."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "Die Integration ist nicht geladen.")
        return
    connection.send_result(
        msg["id"],
        {
            "available": coordinator.last_update_success,
            "last_success": coordinator.last_success.isoformat() if coordinator.last_success else None,
            "stale": not coordinator.last_update_success,
            "capabilities": {
                name: {
                    "available": name == "epg_search" and coordinator.epg_search_supported,
                    "reason": (
                        None
                        if name == "epg_search" and coordinator.epg_search_supported
                        else "Auf diesem Receiver noch nicht nachgewiesen."
                    ),
                }
                for name in CAPABILITIES
            },
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/epg/search",
        vol.Required("entry_id"): str,
        vol.Required("query"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    }
)
@websocket_api.async_response
async def websocket_epg_search(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Search the EPG and report timer state using the current snapshot."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "Die Integration ist nicht geladen.")
        return
    try:
        events = [parse_event(item) for item in await coordinator.client.async_search_epg(msg["query"])]
    except (OpenWebifError, InvalidResponse):
        connection.send_error(msg["id"], "epg_error", "Die EPG-Suche ist fehlgeschlagen.")
        return
    coordinator.epg_search_supported = True
    stale = not coordinator.last_update_success
    connection.send_result(
        msg["id"],
        {
            "events": [
                {
                    **event,
                    "timer_status": "unknown"
                    if stale
                    else match_timer_status(event, coordinator.data.timers),
                }
                for event in events
            ],
            "timers_stale": stale,
            "timers_last_success": (
                coordinator.last_success.isoformat() if coordinator.last_success else None
            ),
        },
    )


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register status commands once for the integration."""
    websocket_api.async_register_command(hass, websocket_status)
    websocket_api.async_register_command(hass, websocket_epg_search)
