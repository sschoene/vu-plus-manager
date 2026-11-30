"""Asynchronous OpenWebif client."""

import asyncio
import json
from typing import Any

import aiohttp
from yarl import URL

from .const import DEFAULT_TIMEOUT, EPG_SEARCH, MOVIE_LIST, TIMER_ADD_BY_EVENT, TIMER_LIST
from .models import InvalidResponse, ReceiverData, parse_items


class OpenWebifError(Exception):
    """A receiver request failed."""


class AuthenticationError(OpenWebifError):
    """The receiver rejected authentication."""


class ConnectionError(OpenWebifError):
    """The receiver could not be reached."""


class ResponseError(OpenWebifError):
    """The receiver returned an invalid response."""


class ApiError(OpenWebifError):
    """The receiver reported an API error."""


class OpenWebifClient:
    """Communicate with a receiver without exposing credentials."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        *,
        scheme: str,
        host: str,
        port: int,
        username: str = "",
        password: str = "",
    ) -> None:
        """Store connection settings and use the Home Assistant HTTP session."""
        self._session = session
        self._base_url = URL.build(scheme=scheme, host=host, port=port)
        self._auth = aiohttp.BasicAuth(username, password) if username else None

    async def _get(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        """Fetch and validate JSON, even when the content type is incorrect."""
        try:
            async with self._session.get(
                self._base_url.with_path(path),
                params=params,
                auth=self._auth,
                timeout=aiohttp.ClientTimeout(total=DEFAULT_TIMEOUT),
                allow_redirects=False,
            ) as response:
                if response.status in (401, 403):
                    raise AuthenticationError("Receiver authentication failed")
                if response.status < 200 or response.status >= 300:
                    raise ResponseError(f"Receiver returned HTTP {response.status}")
                try:
                    payload = await response.json(content_type=None)
                except (json.JSONDecodeError, UnicodeDecodeError, aiohttp.ContentTypeError) as err:
                    raise ResponseError("Receiver returned invalid JSON") from err
        except (asyncio.TimeoutError, aiohttp.ClientError) as err:
            raise ConnectionError("Receiver connection failed or timed out") from err
        if not isinstance(payload, dict):
            raise ResponseError("Receiver returned a non-object response")
        if payload.get("result") is False:
            message = payload.get("message")
            raise ApiError(str(message) if isinstance(message, str) else "Receiver rejected request")
        return payload

    async def async_get_timers(self) -> tuple[dict[str, Any], ...]:
        """Read the receiver timer list."""
        try:
            return parse_items(await self._get(TIMER_LIST), "timers")
        except InvalidResponse as err:
            raise ResponseError("Invalid timer list") from err

    async def async_get_recordings(self) -> tuple[dict[str, Any], ...]:
        """Read the receiver's default recording list."""
        try:
            return parse_items(await self._get(MOVIE_LIST), "movies")
        except InvalidResponse as err:
            raise ResponseError("Invalid recording list") from err

    async def async_search_epg(self, query: str) -> tuple[dict[str, Any], ...]:
        """Search EPG on demand; the caller must provide a non-empty query."""
        if not query.strip():
            raise ValueError("Search query must not be empty")
        try:
            return parse_items(await self._get(EPG_SEARCH, {"search": query}), "events")
        except InvalidResponse as err:
            raise ResponseError("Invalid EPG result") from err

    async def async_create_epg_timer(self, service: str, event_id: int) -> str:
        """Create an EPG timer and require an explicit success response."""
        payload = await self._get(TIMER_ADD_BY_EVENT, {"sRef": service, "eventid": str(event_id)})
        if payload.get("result") is not True:
            raise ResponseError("Receiver did not confirm timer creation")
        message = payload.get("message")
        if not isinstance(message, str):
            raise ResponseError("Receiver returned an invalid timer response")
        return message

    async def async_get_snapshot(self) -> ReceiverData:
        """Fetch both lists as one snapshot."""
        timers, recordings = await asyncio.gather(
            self.async_get_timers(), self.async_get_recordings()
        )
        return ReceiverData(timers=timers, recordings=recordings)
