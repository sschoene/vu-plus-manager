"""Constants for Vu+ Manager."""

from datetime import timedelta

DOMAIN = "vuplus_manager"
CONF_SCHEME = "scheme"
CONF_ENABLE_EPG_TIMER_CREATE = "enable_epg_timer_create"
DEFAULT_PORT = 80
DEFAULT_TIMEOUT = 15
UPDATE_INTERVAL = timedelta(minutes=5)

TIMER_LIST = "/api/timerlist"
MOVIE_LIST = "/api/movielist"
EPG_SEARCH = "/api/epgsearch"
TIMER_ADD_BY_EVENT = "/api/timeraddbyeventid"

CAPABILITIES = (
    "epg_search",
    "bouquets",
    "timed_epg",
    "timer_create",
    "timer_edit",
    "timer_delete",
    "recording_folders",
    "recording_delete",
    "recording_stop",
    "autotimer",
)
