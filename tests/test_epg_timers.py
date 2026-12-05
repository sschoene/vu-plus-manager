"""Tests for parsing EPG search results and matching receiver timers."""

from datetime import datetime
import pytest
from zoneinfo import ZoneInfo

from custom_components.vuplus_manager.epg import parse_event, program_rows
from custom_components.vuplus_manager.models import InvalidResponse
from custom_components.vuplus_manager.timers import local_timer_timestamp, match_timer_status, parse_timer, recording_in_progress, recording_scheduled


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


def test_program_rows_deduplicate_and_report_incomplete_or_ambiguous():
    """Keep service order and never claim an absent or ambiguous event is known."""
    services = [{"ref": "one:", "name": "One"}, {"ref": "two:", "name": "Two"}]
    current = parse_event({"id": 1, "sref": "one:", "title": "Current", "begin_timestamp": 90, "duration_sec": 30})
    next_event = parse_event({"id": 2, "sref": "one:", "title": "Next", "begin_timestamp": 120, "duration_sec": 30})
    rows = program_rows(services, [next_event, current, current], 100)
    assert rows == [
        {"service": services[0], "current": current, "next": next_event, "current_status": "available", "next_status": "candidate", "events": [current, next_event]},
        {"service": services[1], "current": None, "next": None, "current_status": "incomplete", "next_status": "incomplete", "events": []},
    ]
    overlapping = parse_event({"id": 3, "sref": "one:", "title": "Overlap", "begin_timestamp": 110, "duration_sec": 20})
    rows = program_rows(services, [current, overlapping, next_event], 100)
    assert rows[0]["current"] == current
    assert rows[0]["next"] is None
    assert rows[0]["next_status"] == "ambiguous"
    rows = program_rows(services, [current, {**current, "id": 4}], 100)
    assert rows[0]["current"] is None
    assert rows[0]["current_status"] == "ambiguous"
    assert rows[0]["next_status"] == "ambiguous"
    with pytest.raises(InvalidResponse):
        program_rows(services, [current, {**current, "title": "Different"}], 100)


def test_program_rows_without_current_keep_future_candidate():
    """A missing current event is incomplete even when a later event exists."""
    service = {"ref": "one:", "name": "One"}
    future = parse_event({"id": 1, "sref": "one:", "title": "Future", "begin_timestamp": 110, "duration_sec": 30})
    row = program_rows([service], [future], 100)[0]
    assert row["current"] is None
    assert row["current_status"] == "incomplete"
    assert row["next"] == future
    assert row["next_status"] == "candidate"
    later = {**future, "begin_timestamp": 150, "end_timestamp": 180}
    row = program_rows([service], [later, future], 100)[0]
    assert row["next"] == future


def test_program_rows_cross_local_midnight():
    """Keep the current event and successor ordered across a date boundary."""
    midnight = int(datetime(2026, 12, 4, tzinfo=ZoneInfo("Europe/Berlin")).timestamp())
    service = {"ref": "one:", "name": "One"}
    current = parse_event({"id": 1, "sref": "one:", "title": "Current", "begin_timestamp": midnight - 1800, "duration_sec": 3600})
    following = parse_event({"id": 2, "sref": "one:", "title": "Next", "begin_timestamp": midnight + 1800, "duration_sec": 3600})
    row = program_rows([service], [following, current], midnight)[0]
    assert row["current"] == current
    assert row["next"] == following
    assert row["next_status"] == "candidate"


def test_manual_times_reject_dst_gaps_and_folds():
    """Do not silently shift nonexistent or ambiguous local times."""
    zone = ZoneInfo("Europe/Berlin")
    assert local_timer_timestamp("2026-03-29T01:30", zone) == 1774744200
    for value in ("2026-03-29T02:30", "2026-10-25T02:30", "2026-02-30T12:00", "2026-03-29T01:30Z"):
        with pytest.raises(ValueError):
            local_timer_timestamp(value, zone)


@pytest.mark.parametrize(
    "change",
    [
        {"id": None},
        {"begin_timestamp": "not a timestamp"},
        {"duration_sec": 0},
        {"begin_timestamp": 8640000000000},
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


def test_recording_indicator_requires_a_matching_running_recording(event):
    """Distinguish a live recording from scheduled, disabled and zap timers."""
    now = event["begin_timestamp"] + 60
    timer = {
        "serviceref": event["sref"], "eit": event["id"], "begin": now - 120,
        "end": event["end_timestamp"] + 60, "state": 2, "disabled": 0,
        "justplay": 0, "cancelled": False, "repeated": 0,
    }
    assert recording_in_progress(event, (timer,), now)
    for change in (
        {"state": 0}, {"state": 3}, {"disabled": 1}, {"justplay": 1},
        {"cancelled": True}, {"cancelled": None}, {"serviceref": "other:"},
        {"eit": event["id"] + 1, "begin": now}, {"begin": now + 1},
        {"end": now}, {"begin": None},
    ):
        assert not recording_in_progress(event, ({**timer, **change},), now)
    assert not recording_in_progress(event, (timer,), event["begin_timestamp"] - 1)
    assert not recording_in_progress(event, (timer,), event["end_timestamp"])
    covered = {**timer, "eit": 0, "begin": event["begin_timestamp"] - 60}
    assert recording_in_progress(event, (covered,), now)
    assert not recording_in_progress({**event, "id": 0}, ({**covered, "begin": now},), now)


def test_scheduled_recording_indicator_requires_a_future_matching_recording(event):
    """Distinguish scheduled recordings from zap, disabled and unrelated timers."""
    now = event["begin_timestamp"] - 3600
    timer = {
        "serviceref": event["sref"], "eit": event["id"],
        "begin": event["begin_timestamp"] - 60, "end": event["end_timestamp"] + 60,
        "state": 0, "disabled": 0, "justplay": 0, "cancelled": False, "repeated": 0,
    }
    assert recording_scheduled(event, (timer,), now)
    for change in (
        {"state": 3}, {"state": None}, {"disabled": 1}, {"justplay": 1},
        {"cancelled": True}, {"cancelled": None}, {"serviceref": "other:"},
        {"begin": event["end_timestamp"]}, {"end": event["begin_timestamp"]},
        {"eit": event["id"] + 1, "begin": event["begin_timestamp"], "end": event["end_timestamp"] - 60},
    ):
        assert not recording_scheduled(event, ({**timer, **change},), now)
    assert not recording_scheduled(event, (timer,), event["begin_timestamp"])
    assert recording_scheduled(event, ({**timer, "state": 1},), now)
    assert recording_scheduled(event, ({**timer, "state": 2},), now)
    assert recording_scheduled(event, ({**timer, "eit": 0},), now)
    assert not recording_scheduled({**event, "id": 0}, ({**timer, "eit": 0, "begin": event["begin_timestamp"] + 60},), now)
    assert recording_scheduled(event, ({**timer, "repeated": 1},), now)
    assert not recording_scheduled(event, ({**timer, "repeated": 1, "begin": timer["begin"] - 7 * 86400, "end": timer["end"] - 7 * 86400},), now)


def test_unusable_timer_data_is_unknown_not_none(event):
    """Do not conclude there is no timer when matching data is incomplete."""
    assert match_timer_status(event, ({"serviceref": event["sref"], "eit": 99},)) == "unknown"
    assert match_timer_status(event, ({"serviceref": event["sref"], "eit": 42},)) == "unknown"
    assert match_timer_status(event, ({"eit": 42, "disabled": 0},)) == "unknown"


def test_unmatched_recurring_timer_cannot_be_assumed_absent(event):
    """A later occurrence may match even when the listed interval does not."""
    timer = {
        "serviceref": event["sref"], "eit": 99,
        "begin": event["begin_timestamp"] - 7 * 86400,
        "end": event["end_timestamp"] - 7 * 86400,
        "disabled": 0, "repeated": 127,
    }
    assert match_timer_status(event, (timer,)) == "unknown"
    assert match_timer_status(event, ({**timer, "disabled": 1},)) == "unknown"
    assert match_timer_status(event, ({**timer, "eit": event["id"]},)) == "unknown"
    assert match_timer_status(event, ({**timer, "eit": event["id"], "begin": None},)) == "unknown"
    assert match_timer_status(event, ({**timer, "repeated": "invalid"},)) == "unknown"
    assert match_timer_status(event, ({key: value for key, value in timer.items() if key != "repeated"},)) == "unknown"
    assert match_timer_status(event, ({**timer, "repeated": 0},)) == "none"
    assert match_timer_status(event, ({**timer, "serviceref": "another:"},)) == "none"
    assert match_timer_status(event, ({
        **timer, "eit": event["id"], "begin": event["begin_timestamp"],
        "end": event["begin_timestamp"] + 60,
    },)) == "active"
    assert match_timer_status(event, (timer, {
        **timer, "eit": event["id"], "begin": event["begin_timestamp"],
        "end": event["end_timestamp"], "repeated": 0,
    })) == "active"


def test_timer_display_fields_are_safe_and_preserve_unknowns():
    """Expose display metadata without receiver paths or assumed repeat semantics."""
    timer = parse_timer({
        "name": "Test", "servicename": "Station", "begin": "100", "end": 200,
        "disabled": 0, "repeated": False, "filename": "/private/file.ts",
        "dirname": "/private", "serviceref": "private-reference",
    })
    assert timer == {
        "title": "Test", "service": "Station", "begin": 100, "end": 200,
        "enabled": True, "repeat": 0,
    }
    assert parse_timer({"disabled": 2, "repeated": 4})["enabled"] is None
    for repeated in range(128):
        assert parse_timer({"repeated": repeated})["repeat"] == repeated
        assert parse_timer({"repeated": str(repeated)})["repeat"] == repeated
    for repeated in (True, -1, 128, "invalid", None):
        assert parse_timer({"repeated": repeated})["repeat"] is None
    assert parse_timer({})["begin"] is None


@pytest.mark.parametrize("item", [
    {"name": []}, {"servicename": 1}, {"begin": True}, {"end": "bad"},
    {"begin": 200, "end": 100}, {"begin": 8640000000001},
])
def test_invalid_timer_display_fields_are_rejected(item):
    """Report malformed receiver data instead of hiding it or crashing the UI."""
    with pytest.raises(InvalidResponse):
        parse_timer(item)
