"""Tests for parsing EPG search results and matching receiver timers."""

import pytest

from custom_components.vuplus_manager.epg import parse_event
from custom_components.vuplus_manager.models import InvalidResponse
from custom_components.vuplus_manager.timers import match_timer_status


@pytest.fixture
def event():
    """Provide an event with Unix times spanning local clock changes."""
    return parse_event(
        {
            "id": 42,
            "sref": "1:0:1:100:",
            "sname": "Sender",
            "title": "Sendung",
            "begin_timestamp": 1792888200,
            "duration_sec": 7200,
        }
    )


def test_event_times_use_unix_seconds(event):
    """Calculate event end without formatted dates or local-time arithmetic."""
    assert event["end_timestamp"] == 1792895400


@pytest.mark.parametrize(
    "change",
    [
        {"id": None},
        {"begin_timestamp": "not a timestamp"},
        {"duration_sec": 0},
        {"sref": ":"},
        {"shortdesc": []},
    ],
)
def test_invalid_event_rejected(change):
    """Do not present malformed receiver events as valid results."""
    raw = {"id": 42, "sref": "service:", "title": "Title", "begin_timestamp": 100, "duration_sec": 60}
    raw.update(change)
    with pytest.raises(InvalidResponse):
        parse_event(raw)


def test_same_event_id_on_another_service_does_not_match(event):
    """Event IDs are not globally unique across services."""
    timers = ({"serviceref": "1:0:1:200:", "eit": 42, "disabled": 0},)
    assert match_timer_status(event, timers) == "none"


def test_timer_coverage_and_disabled_state(event):
    """Match full coverage and distinguish disabled from active timers."""
    timer = {
        "serviceref": "1:0:1:100",
        "eit": -1,
        "begin": event["begin_timestamp"] - 300,
        "end": event["end_timestamp"] + 300,
        "disabled": 1,
    }
    assert match_timer_status(event, (timer,)) == "disabled"
    assert match_timer_status(event, (timer, {**timer, "disabled": 0})) == "active"


def test_unusable_timer_data_is_unknown_not_none(event):
    """Do not conclude there is no timer when matching data is incomplete."""
    assert match_timer_status(event, ({"serviceref": event["sref"], "eit": 99},)) == "unknown"
    assert match_timer_status(event, ({"serviceref": event["sref"], "eit": 42},)) == "unknown"
    assert match_timer_status(event, ({"eit": 42, "disabled": 0},)) == "unknown"
