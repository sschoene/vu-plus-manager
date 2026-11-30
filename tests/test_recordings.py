"""Tests for recording metadata filtering and sorting."""

import pytest

from custom_components.vuplus_manager.models import InvalidResponse
from custom_components.vuplus_manager.recordings import filter_recordings, parse_recording


def test_filter_and_sort_recordings_without_exposing_paths():
    """Search metadata, restrict the service and order by timestamp."""
    items = (
        {"eventname": "Rennen", "servicename": "Sender", "recordingtime": "100", "filename": "/private/file.ts"},
        {"eventname": "Training", "description": "Rennen Vorschau", "servicename": "Sender", "recordingtime": 200},
        {"eventname": "Rennen", "servicename": "Anderer", "recordingtime": 300},
        {"eventname": "Rennen ohne Datum", "servicename": "Sender"},
    )
    results = filter_recordings(items, query="RENNEN", service="Sender", sort="date_desc")
    assert [item["title"] for item in results] == ["Training", "Rennen", "Rennen ohne Datum"]
    assert "filename" not in results[1]
    assert results[1]["recording_time"] == 100
    results = filter_recordings(items, query="", service="Sender", sort="date_asc")
    assert [item["recording_time"] for item in results] == [100, 200, None]
    results = filter_recordings(items, query="", service="Sender", sort="title")
    assert [item["title"] for item in results] == ["Rennen", "Rennen ohne Datum", "Training"]
    results = filter_recordings(items, query="no match", service=None, sort="title")
    assert results == []


@pytest.mark.parametrize("item", [{"recordingtime": "bad"}, {"eventname": []}, {"recordingtime": True}])
def test_invalid_metadata_is_not_silently_discarded(item):
    """Reject malformed data rather than presenting it as valid metadata."""
    with pytest.raises(InvalidResponse):
        parse_recording(item)
