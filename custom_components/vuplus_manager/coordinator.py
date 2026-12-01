"""Coordinate receiver polling and report data freshness."""

import asyncio
from datetime import datetime
import logging
import secrets

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import AuthenticationError, OpenWebifClient, OpenWebifError
from .const import DOMAIN, UPDATE_INTERVAL
from .models import ReceiverData

_LOGGER = logging.getLogger(__name__)


class VuPlusCoordinator(DataUpdateCoordinator[ReceiverData]):
    """Poll receiver data and retain the last successful refresh time."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: OpenWebifClient) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        self.client = client
        self.last_success: datetime | None = None
        self.epg_search_supported = False
        self.bouquets_supported = False
        self.timed_epg_supported = False
        self.timer_create_lock = asyncio.Lock()
        self.uncertain_timer_creations: set[tuple[str, int]] = set()
        self.uncertain_timer_operations: set[tuple[str, int, int]] = set()
        self.uncertain_recurring_services: set[str] = set()
        self.recording_folders: dict[str, str] = {}
        self.recording_folders_supported = False
        self.recording_uncertain = False
        self.consumed_recording_tokens: set[str] = set()
        self.autotimer_supported = False
        self.autotimer_lock = asyncio.Lock()
        self.autotimer_uncertain = False
        self.timer_action_secret = secrets.token_bytes(32)

    async def _async_update_data(self) -> ReceiverData:
        """Fetch current receiver data or make the failure visible to HA."""
        try:
            result = await self.client.async_get_snapshot()
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed("Receiver authentication failed") from err
        except OpenWebifError as err:
            raise UpdateFailed(f"Receiver update failed ({type(err).__name__})") from err
        self.last_success = dt_util.utcnow()
        return result
