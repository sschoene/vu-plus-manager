"""Authorization for receiver-changing WebSocket commands."""

from collections.abc import Callable
from functools import wraps
from typing import Any

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import Unauthorized


def can_control_receiver(connection: websocket_api.ActiveConnection) -> bool:
    """Allow active users with HA-wide entity control, but not read-only users."""
    user = connection.user
    return bool(user is not None and user.is_active and user.permissions.access_all_entities(POLICY_CONTROL))


def require_receiver_control(
    func: Callable[[HomeAssistant, websocket_api.ActiveConnection, dict[str, Any]], None],
) -> Callable[[HomeAssistant, websocket_api.ActiveConnection, dict[str, Any]], None]:
    """Reject receiver writes unless the authenticated user has control access."""
    @wraps(func)
    def authorized(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        """Check authorization before scheduling the command."""
        if not can_control_receiver(connection):
            raise Unauthorized
        func(hass, connection, msg)

    return authorized
