"""Models and parsers for the documented OpenWebif response shapes."""

from dataclasses import dataclass
from typing import Any


class InvalidResponse(ValueError):
    """The receiver returned an invalid response."""


def parse_items(payload: dict[str, Any], key: str) -> tuple[dict[str, Any], ...]:
    """Validate a receiver list without inventing fields not yet verified."""
    items = payload.get(key)
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise InvalidResponse(f"Invalid {key} list")
    return tuple(items)


@dataclass(frozen=True, slots=True)
class ReceiverData:
    """Snapshot of the receiver's most recently fetched lists."""

    timers: tuple[dict[str, Any], ...]
    recordings: tuple[dict[str, Any], ...]
