"""Constants for Vu+ Manager."""

from datetime import timedelta

DOMAIN = "vuplus_manager"
CONF_SCHEME = "scheme"
CONF_INCLUDE_RADIO = "include_radio"
CONF_ENABLE_TMDB = "enable_tmdb"
CONF_TMDB_TOKEN = "tmdb_token"
CONF_ENABLE_EPG_TIMER_CREATE = "enable_epg_timer_create"
CONF_ENABLE_TIMER_MANAGEMENT = "enable_timer_management"
CONF_ENABLE_TIMER_EDIT = "enable_timer_edit"
CONF_ENABLE_TIMER_RESCHEDULE = "enable_timer_reschedule"
CONF_ENABLE_AUTOTIMER_MANAGEMENT = "enable_autotimer_management"
CONF_ENABLE_AUTOTIMER_ACTIVATION = "enable_autotimer_activation"
CONF_ACCEPT_AUTOTIMER_VPS_RISK = "accept_autotimer_vps_risk"
CONF_ENABLE_RECORDING_DELETE = "enable_recording_delete"
CONF_ENABLE_RECORDING_STOP_DELETE = "enable_recording_stop_delete"
CONF_ENABLE_RECORDING_STOP = "enable_recording_stop"
CONF_ENABLE_INSTANT_RECORDING = "enable_instant_recording"
CONF_ENABLE_RECORDING_PLAYBACK = "enable_recording_playback"
CONF_ENABLE_RECEIVER_CONTROL = "enable_receiver_control"
CONF_ENABLE_RECEIVER_POWER = "enable_receiver_power"
DEFAULT_PORT = 80
DEFAULT_TIMEOUT = 15
UPDATE_INTERVAL = timedelta(minutes=5)

TIMER_LIST = "/api/timerlist"
MOVIE_LIST = "/api/movielist"
EPG_SEARCH = "/api/epgsearch"
BOUQUETS = "/api/bouquets"
SERVICES = "/api/getservices"
EPG_MULTI = "/api/epgmulti"
TIMER_ADD_BY_EVENT = "/api/timeraddbyeventid"
TIMER_ADD = "/api/timeradd"
TIMER_TOGGLE = "/api/timertogglestatus"
TIMER_DELETE = "/api/timerdelete"
TIMER_CHANGE = "/api/timerchange"

CAPABILITIES = (
    "epg_search",
    "bouquets",
    "timed_epg",
    "timer_create",
    "manual_timer_create",
    "timer_toggle",
    "timer_edit",
    "timer_delete",
    "recording_folders",
    "recording_delete",
    "recording_stop",
    "autotimer",
)
