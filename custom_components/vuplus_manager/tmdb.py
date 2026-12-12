"""Optional TMDB movie lookup, with bounded in-memory caching."""

import asyncio
from collections import OrderedDict
from collections.abc import Callable
import json
import math
import re
import time
from typing import Any, TypedDict

import aiohttp

_BASE_URL = "https://api.themoviedb.org/3"
_CACHE_SECONDS = 86400
_MAX_CACHE = 256
_MAX_RESPONSE = 1_000_000
_IMDB_ID = re.compile(r"tt[0-9]{7,10}")
_POSTER_PATH = re.compile(r"/[A-Za-z0-9_-]{1,128}\.(?:jpg|jpeg|png|webp)")


class TmdbError(Exception):
    """A TMDB request or response could not be used."""


class MovieMatch(TypedDict):
    """Movie candidate returned by a bounded search."""

    id: int
    title: str
    year: str


class MovieSearch(TypedDict):
    """Candidates and whether the complete result set was examined."""

    matches: list[MovieMatch]
    complete: bool


class TmdbClient:
    """Request movie metadata without exposing the API token."""

    def __init__(
        self, session: aiohttp.ClientSession, token: str, *, base_url: str = _BASE_URL,
        enabled: Callable[[], bool] = lambda: True,
    ) -> None:
        self._session = session
        self._token = token
        self._base_url = base_url
        self._enabled = enabled
        self._cache: OrderedDict[tuple[str, ...], tuple[float, Any]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def _get(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        try:
            async with self._session.get(
                self._base_url + path, params=params,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False,
            ) as response:
                if response.status != 200:
                    raise TmdbError(f"TMDB returned HTTP {response.status}")
                data = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    data.extend(chunk)
                    if len(data) > _MAX_RESPONSE:
                        raise TmdbError("TMDB response is too large")
            payload = json.loads(data)
        except (asyncio.TimeoutError, aiohttp.ClientError, UnicodeDecodeError, json.JSONDecodeError):
            raise TmdbError("TMDB request failed or returned invalid JSON") from None
        if not isinstance(payload, dict):
            raise TmdbError("Invalid TMDB response")
        return payload

    def _cached(self, key: tuple[str, ...]) -> Any:
        cached = self._cache.get(key)
        if cached and cached[0] > time.monotonic():
            self._cache.move_to_end(key)
            return cached[1]
        self._cache.pop(key, None)
        return None

    def _store(self, key: tuple[str, ...], value: Any) -> None:
        self._cache[key] = (time.monotonic() + _CACHE_SECONDS, value)
        self._cache.move_to_end(key)
        while len(self._cache) > _MAX_CACHE:
            self._cache.popitem(last=False)

    async def search(self, title: str, language: str) -> MovieSearch:
        """Return candidates without choosing an ambiguous match."""
        async with self._lock:
            if not self._enabled():
                raise TmdbError("TMDB is disabled")
            return await self._search(title, language)

    async def _search(self, title: str, language: str) -> MovieSearch:
        key = ("search", language, title)
        cached = self._cached(key)
        if cached is not None:
            return cached
        payload = await self._get("/search/movie", {"query": title, "language": language, "include_adult": "false"})
        raw = payload.get("results")
        pages, total = payload.get("total_pages"), payload.get("total_results")
        if (not isinstance(raw, list) or len(raw) > 20
                or type(pages) is not int or pages < 0
                or type(total) is not int or total < len(raw)):
            raise TmdbError("Invalid TMDB search results")
        matches: list[MovieMatch] = []
        for item in raw:
            if not isinstance(item, dict) or type(item.get("id")) is not int or item["id"] <= 0 or not isinstance(item.get("title"), str):
                raise TmdbError("Invalid TMDB search result")
            date = item.get("release_date")
            matches.append({"id": item["id"], "title": item["title"], "year": date[:4] if isinstance(date, str) else ""})
        result = MovieSearch(
            matches=matches,
            complete=(pages == 1 or (pages == 0 and total == 0)) and total == len(matches),
        )
        self._store(key, result)
        return result

    async def details(self, movie_id: int, language: str) -> dict[str, Any]:
        """Return a validated subset of movie information."""
        async with self._lock:
            if not self._enabled():
                raise TmdbError("TMDB is disabled")
            return await self._details(movie_id, language)

    async def _details(self, movie_id: int, language: str) -> dict[str, Any]:
        key = ("details", language, str(movie_id))
        cached = self._cached(key)
        if cached is not None:
            return cached
        payload = await self._get(f"/movie/{movie_id}", {"language": language, "append_to_response": "external_ids"})
        external = payload.get("external_ids")
        rating, votes = payload.get("vote_average"), payload.get("vote_count")
        if (payload.get("id") != movie_id or not isinstance(payload.get("title"), str)
                or not isinstance(external, dict) or type(rating) not in (int, float)
                or not math.isfinite(rating) or not 0 <= rating <= 10
                or type(votes) is not int or votes < 0):
            raise TmdbError("Invalid TMDB movie details")
        imdb = external.get("imdb_id")
        poster = payload.get("poster_path")
        if poster is not None and (not isinstance(poster, str) or not _POSTER_PATH.fullmatch(poster)):
            raise TmdbError("Invalid TMDB poster path")
        date, overview = payload.get("release_date"), payload.get("overview")
        result = {
            "id": movie_id, "title": payload["title"],
            "year": date[:4] if isinstance(date, str) else "",
            "overview": overview if isinstance(overview, str) else "",
            "rating": rating, "votes": votes,
            "imdb_id": imdb if isinstance(imdb, str) and _IMDB_ID.fullmatch(imdb) else None,
            "poster_path": poster,
        }
        self._store(key, result)
        return result
