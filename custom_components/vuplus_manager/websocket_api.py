"""Read-only status API; receiver mutations are intentionally unavailable."""

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import CAPABILITIES, DOMAIN
from .coordinator import VuPlusCoordinator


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
                name: {"available": False, "reason": "Auf diesem Receiver noch nicht nachgewiesen."}
                for name in CAPABILITIES
            },
        },
    )


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register status commands once for the integration."""
    websocket_api.async_register_command(hass, websocket_status)
