"""Asynchronous OpenWebif client."""

import asyncio
import json
from typing import Any
from urllib.parse import unquote

import aiohttp
from yarl import URL

from .const import BOUQUETS, DEFAULT_TIMEOUT, EPG_MULTI, EPG_SEARCH, MOVIE_LIST, SERVICES, TIMER_ADD, TIMER_ADD_BY_EVENT, TIMER_CHANGE, TIMER_DELETE, TIMER_LIST, TIMER_TOGGLE
from .epg import NamedReference, parse_named_reference
from .models import InvalidResponse, ReceiverData, parse_items
from .timers import EditableTimerIdentity
from .autotimer import parse_xml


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

    async def async_get_standby(self) -> bool:
        """Read an explicit standby state without changing the receiver."""
        payload = await self._get("/api/powerstate")
        if payload.get("result") is not True or type(payload.get("instandby")) is not bool:
            raise ResponseError("Invalid receiver power state")
        return payload["instandby"]

    async def async_wake_receiver(self) -> None:
        """Request wakeup and require an explicit receiver response."""
        payload = await self._get("/api/powerstate", {"newstate": "4"})
        if payload.get("result") is not True:
            raise ResponseError("Receiver did not confirm wakeup")

    async def async_standby_receiver(self) -> None:
        """Request standby and require an explicit receiver response."""
        payload = await self._get("/api/powerstate", {"newstate": "5"})
        if payload.get("result") is not True:
            raise ResponseError("Receiver did not confirm standby")

    async def async_record_now(self) -> dict[str, Any]:
        """Start recording the receiver's current service and return its timer."""
        payload = await self._get("/api/recordnow")
        timer = payload.get("newtimer")
        if payload.get("result") is not True or not isinstance(timer, dict):
            raise ResponseError("Receiver did not confirm the new recording timer")
        return timer

    async def async_zap(self, service: str) -> None:
        """Request a receiver-derived service and require explicit acceptance."""
        payload = await self._get("/api/zap", {"sRef": service})
        if payload.get("result") is not True:
            raise ResponseError("Receiver did not confirm channel change")

    async def async_get_current_service(self) -> str:
        """Read the current service reference for post-change verification."""
        payload = await self._get("/api/getcurrent")
        info = payload.get("info")
        if not isinstance(info, dict) or info.get("result") is not True:
            raise ResponseError("Current receiver service is unavailable")
        reference = info.get("ref")
        if not isinstance(reference, str) or not reference.rstrip(":"):
            raise ResponseError("Invalid current receiver service")
        return reference

    async def async_get_current_filename(self) -> str:
        """Read the receiver-reported active recording path, or an empty string."""
        payload = await self._get("/api/statusinfo")
        filename = payload.get("currservice_filename")
        if not isinstance(filename, str):
            raise ResponseError("Current recording identity is unavailable")
        filename = unquote(filename)
        if filename and (not filename.startswith("/") or "\x00" in filename or len(filename) > 4096):
            raise ResponseError("Invalid current recording identity")
        return filename

    async def async_playback_command(self, command: str) -> None:
        """Send a fixed native MoviePlayer remote-control key."""
        codes = {"pause": "119", "resume": "207", "stop": "128"}
        if command not in codes:
            raise ValueError("Invalid playback command")
        payload = await self._get("/api/remotecontrol", {"command": codes[command]})
        if payload.get("result") is not True:
            raise ResponseError("Receiver did not accept playback command")

    async def async_get_recording_locations(self) -> list[str]:
        """Read receiver-configured recording locations without accepting browser paths."""
        payload = await self._get("/api/getlocations")
        locations = payload.get("locations")
        if not isinstance(locations, list) or not all(isinstance(item, str) for item in locations):
            raise ResponseError("Invalid recording locations")
        return locations

    async def async_delete_recording(self, reference: str) -> None:
        """Use receiver-managed deletion, never bypassing its trash configuration."""
        payload = await self._get("/api/moviedelete", {"sRef": reference})
        if payload.get("result") is not True:
            raise ResponseError("Receiver did not confirm recording deletion")

    async def async_get_recording_directory(self, directory: str) -> dict[str, Any]:
        """Read recordings and bookmarks for a server-validated receiver directory."""
        payload = await self._get(MOVIE_LIST, {"dirname": directory})
        try:
            parse_items(payload, "movies")
        except InvalidResponse as err:
            raise ResponseError("Invalid recording directory") from err
        return payload

    async def async_autotimer_request(self, path: str = "/autotimer", params: dict[str, str] | None = None) -> bytes:
        """Fetch bounded AutoTimer XML using the receiver's configured authentication."""
        try:
            async with self._session.get(
                self._base_url.with_path(path), params=params, auth=self._auth,
                timeout=aiohttp.ClientTimeout(total=DEFAULT_TIMEOUT), allow_redirects=False,
            ) as response:
                if response.status in (401, 403):
                    raise AuthenticationError("Receiver authentication failed")
                if response.status != 200:
                    raise ResponseError(f"AutoTimer returned HTTP {response.status}")
                chunks = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    chunks.extend(chunk)
                    if len(chunks) > 2_000_000:
                        raise ResponseError("AutoTimer response is too large")
        except (asyncio.TimeoutError, aiohttp.ClientError) as err:
            raise ConnectionError("AutoTimer connection failed or timed out") from err
        return bytes(chunks)

    async def async_write_autotimer(self, action: str, params: dict[str, str]) -> None:
        """Require an explicit XML success result for an AutoTimer mutation."""
        if action not in ("edit", "remove"):
            raise ValueError("Invalid AutoTimer action")
        try:
            root = parse_xml(await self.async_autotimer_request(f"/autotimer/{action}", params))
        except InvalidResponse as err:
            raise ResponseError("Invalid AutoTimer write response") from err
        if root.tag != "e2simplexmlresult" or root.findtext("e2state") != "True":
            raise ResponseError("AutoTimer did not confirm the operation")

    async def async_search_epg(self, query: str) -> tuple[dict[str, Any], ...]:
        """Search EPG on demand; the caller must provide a non-empty query."""
        if not query.strip():
            raise ValueError("Search query must not be empty")
        try:
            return parse_items(await self._get(EPG_SEARCH, {"search": query}), "events")
        except InvalidResponse as err:
            raise ResponseError("Invalid EPG result") from err

    async def async_get_bouquets(self, kind: str) -> list[NamedReference]:
        """Read and validate receiver-supplied television or radio bouquets."""
        payload = await self._get(BOUQUETS, {"stype": kind})
        bouquets = payload.get("bouquets")
        if not isinstance(bouquets, list):
            raise ResponseError("Invalid bouquet list")
        try:
            result = []
            for item in bouquets:
                if not isinstance(item, list) or len(item) != 2:
                    raise InvalidResponse("Invalid bouquet entry")
                result.append(parse_named_reference(item[0], item[1]))
            if len({item["ref"] for item in result}) != len(result):
                raise InvalidResponse("Duplicate bouquet reference")
            return result
        except InvalidResponse as err:
            raise ResponseError("Invalid bouquet list") from err

    async def async_get_services(self, bouquet: str) -> tuple[dict[str, Any], ...]:
        """Read the services belonging to a selected bouquet."""
        try:
            return parse_items(await self._get(SERVICES, {"sRef": bouquet}), "services")
        except InvalidResponse as err:
            raise ResponseError("Invalid service list") from err

    async def async_get_bouquet_epg(self, bouquet: str, start: int) -> tuple[dict[str, Any], ...]:
        """Read a two-hour bouquet EPG window."""
        try:
            return parse_items(
                await self._get(EPG_MULTI, {"bRef": bouquet, "time": str(start), "endTime": "120"}),
                "events",
            )
        except InvalidResponse as err:
            raise ResponseError("Invalid bouquet EPG") from err

    async def async_create_epg_timer(self, service: str, event_id: int) -> str:
        """Create an EPG timer and require an explicit success response."""
        return await self._timer_write(TIMER_ADD_BY_EVENT, {"sRef": service, "eventid": str(event_id)})

    async def _timer_write(self, path: str, params: dict[str, str]) -> str:
        """Require an explicit receiver result for a timer mutation."""
        payload = await self._get(path, params)
        if payload.get("result") is not True:
            raise ResponseError("Receiver did not confirm timer operation")
        message = payload.get("message")
        if not isinstance(message, str):
            raise ResponseError("Receiver returned an invalid timer response")
        return message

    async def async_create_manual_timer(self, service: str, begin: int, end: int, name: str, repeated: int = 0) -> str:
        """Create a disabled manual timer with optional weekday recurrence."""
        params = {
            "sRef": service, "begin": str(begin), "end": str(end),
            "name": name, "disabled": "1",
        }
        if repeated:
            params["repeated"] = str(repeated)
        return await self._timer_write(TIMER_ADD, params)

    async def async_change_timer_state(self, action: str, service: str, begin: int, end: int) -> str:
        """Toggle or delete a uniquely identified timer."""
        if action not in ("toggle", "delete"):
            raise ValueError("Invalid timer action")
        return await self._timer_write(
            TIMER_TOGGLE if action == "toggle" else TIMER_DELETE,
            {"sRef": service, "begin": str(begin), "end": str(end)},
        )

    async def async_rename_timer(self, identity: EditableTimerIdentity, name: str) -> str:
        """Rename only the observed default timer profile, preserving its fields."""
        return await self._async_edit_timer(identity, name, identity["begin"], identity["end"])

    async def async_reschedule_timer(self, identity: EditableTimerIdentity, begin: int, end: int) -> str:
        """Change the interval while preserving the original timer properties."""
        return await self._async_edit_timer(identity, identity["name"], begin, end)

    async def _async_edit_timer(self, identity: EditableTimerIdentity, name: str, begin: int, end: int) -> str:
        """Send the observed property-preserving timer change request."""
        return await self._timer_write(TIMER_CHANGE, {
            "sRef": identity["sref"], "begin": str(begin), "end": str(end),
            "channelOld": identity["sref"], "beginOld": str(identity["begin"]), "endOld": str(identity["end"]),
            "name": name, "description": identity["description"], "disabled": str(identity["disabled"]), "justplay": "0",
            "afterevent": "3", "repeated": str(identity.get("repeated", 0)),
            "vpsplugin_enabled": str(int(identity.get("vpsplugin_enabled", False))),
            "vpsplugin_overwrite": str(int(identity.get("vpsplugin_overwrite", False))),
            "vpsplugin_time": "-1",
        })

    async def async_get_snapshot(self) -> ReceiverData:
        """Fetch both lists as one snapshot."""
        timers, recordings = await asyncio.gather(
            self.async_get_timers(), self.async_get_recordings()
        )
        return ReceiverData(timers=timers, recordings=recordings)
