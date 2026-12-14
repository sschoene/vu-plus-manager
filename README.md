# Vu+ Manager

A custom Home Assistant integration for accessing EPG and recording information
from a Vu+ receiver through its local OpenWebif interface.

> **Early development:** This integration is not ready for production use.
> Start with a test Home Assistant instance and a backup. The dashboard card
> supports opt-in timer and recording actions; use only isolated disposable
> data for tests. Recording deletion can be permanent.

## Current features

- Connect one receiver over HTTP or HTTPS, with optional Basic authentication.
- Poll the receiver's timer and default recording lists every five minutes.
- Search the EPG on demand and compare events with existing timers.
- Add independent dashboard search cards with a saved title query, TV bouquet,
  channel selection and future search period; group results by broadcast day.
- Browse TV bouquets in a current/next program timeline, with channel and text
  filters, descriptions and future time selection. Data is bounded and may be
  incomplete; the next displayed program is a candidate.
- View a paginated timer list with enabled/disabled status and snapshot
  freshness. Recurring weekdays are displayed from a Monday-first bitmask;
  not every combination has been verified on the target receiver.
- Browse configured recording locations and their bookmarks, with search,
  channel filtering, sorting, and pagination directly in the card.
- Report connection freshness and unavailable capabilities.
- Display EPG search results and recording metadata in a dashboard card.
- Optionally look up movie information for a selected recording or EPG event
  using TMDB. An exact, unambiguous title is selected automatically; otherwise
  choose a movie. TMDB ratings and an optional IMDb link are shown when available.
- Create EPG timers after an administrator explicitly enables the verified
  capability for this receiver. This is disabled by default.
- With separate administrator opt-in, create disabled manual timers, including
  optional weekday recurrence, enable or disable eligible manual or
  EPG-associated future, non-repeating recording timers, and delete eligible
  manual or EPG-associated future, non-repeating recording timers. Repeating
  timers can be created, but recurring toggle/delete, running, ambiguous and
  otherwise unverified profiles remain unavailable for these controls. EPG
  toggling is locally tested but not receiver-accepted.
- With a further separate opt-in, rename eligible idle timers matching the
  narrowly verified default profile or selected recurring and disabled VPS profiles.
- With an additional default-off option, shift eligible verified timer
  profiles one minute later. Arbitrary time changes are unavailable.
- Discover AutoTimer and display rule criteria and enabled status. Separate
  administrator opt-ins allow disabled-rule management and active creation,
  name/match editing and status changes for supported profiles, subject to
  explicit acceptance of the hidden VPS settings risk.
- With separate default-off administrator options, delete completed TS
  recordings, or stop and delete uniquely associated non-repeating running
  TS recordings. Both require explicit destructive confirmation.
- With a separate default-off option, stop an eligible running recording
  without deleting its file. This requires confirmation. The separate instant
  recording option remains available to WebSocket clients, not the card.
- With separate default-off options, switch to a currently airing TV program
  or independently wake the receiver and put it in standby. Standby control
  requires confirmation and verifies the resulting state.
- With a separate default-off option, open an eligible completed recording on
  the receiver's native player and send pause, resume or stop commands. The
  receiver must already be on. Its reported filename identifies the selected
  recording, but command acceptance does not verify playback or pause state.
  Remote keys can also affect another receiver screen.

The card uses Home Assistant's authenticated WebSocket API; the integration
does not currently provide entities.
No external cloud service is required for the receiver features. The optional
TMDB lookup is disabled by default. When enabled, opening an individual
recording or program's details automatically sends its title to TMDB; available
posters are loaded directly from TMDB by the viewer's browser.

For API contracts, receiver endpoints and safety limits, see the
[interface documentation](docs/interfaces/README.md).

### Not yet available

- Server-side saved EPG searches and automatic timer creation from search cards.
- Verified Radio EPG data on the tested receiver (observed empty) and arbitrary EPG time windows outside the offered two-hour steps.
- Arbitrary timer time changes and edits to profiles not listed as supported.
- Stopping recurring recordings or recordings without a verified timer
  association; deleting unsupported recording formats or ambiguous identities.
- AutoTimer advanced criteria editing and manually triggering rule scans.

Receiver-specific limitations are documented below.

## Requirements and compatibility

- Home Assistant with network access to the receiver's OpenWebif interface.
- One Vu+ receiver running OpenWebif; configure HTTP or HTTPS and, if enabled,
  OpenWebif credentials.
- [HACS](https://hacs.xyz/) for HACS installation, or filesystem access to
  the Home Assistant configuration directory for manual installation.

The tested receiver reports VTi 15.0.04, OpenVuPlus 3.0 and OpenWebif 1.2.8
through its read-only `/api/about` endpoint. An earlier user report listed
OpenWebif 1.2.0; the reason for the difference has not been established.
Compatibility with all image versions and individual API operations has not
been verified. Automated tests have run against Home
Assistant 2025.4.4 with Python 3.13. The user reports successful read-only
checks on Home Assistant 2026.11.3, which has not yet been verified by the
automated test suite.

Evidence labels in this documentation are distinct: **implemented** describes
the local code contract; **locally tested** describes automated tests using
simulated receiver responses; **receiver-observed** describes an isolated
operation on the specific tested device/profile; and **HA acceptance** means
the complete Home Assistant-to-receiver workflow was exercised. The C1–C4
implementation has local tests and profile-specific receiver observations,
but timer-management and timer-edit HA acceptance remains open; see
[safety and evidence](docs/interfaces/safety-and-evidence.md) and
[receiver acceptance](docs/device-acceptance.md).

### Optional TMDB movie information

Obtain a TMDB API Read Access Token from your own TMDB account. In the
integration's options, enable TMDB and enter the token. Home Assistant stores
the token with the integration configuration; it is not shown again in the
options form. Leave the token field empty to retain it, enter a new token to
replace it, or disable TMDB and select the removal option to delete it.

Open a recording's details or an individual EPG event's details to send its
title and language to TMDB. A single exact title match is selected automatically
only when the entire search result set fits on the first page. Otherwise,
choose from the displayed candidates. The chosen movie ID is then sent to TMDB
to retrieve details. You can choose another movie if an automatic match is
incorrect; a recording date is never treated as a release year.
When a poster is available, the browser loads it from `image.tmdb.org`, exposing
the viewer's IP address to TMDB. No API token is sent to the browser. A missing
or unavailable poster does not prevent the other movie details from being shown.
Successful results are cached in memory for up to 24 hours, with at most
256 cached entries. Turning the option off prevents further lookups.
TMDB's own terms and privacy policy apply; its free API has usage conditions,
including non-commercial use. While TMDB is enabled, its attribution appears
once in the footer of each manager or standalone search card. No IMDb rating is
requested.

This product uses the TMDB API but is not endorsed or certified by TMDB.
The bundled logo is supplied by [TMDB](https://www.themoviedb.org/about/logos-attribution).

## Installation

### HACS custom repository

The user reports a successful update through this HACS custom repository on
a test instance. The official HACS validator passed for an earlier commit;
a fresh installation and validation of the intended release commit remain open.

1. In Home Assistant, open **HACS** and select the three-dot menu.
2. Select **Custom repositories**.
3. Add `https://github.com/sschoene/vu-plus-manager` with category
   **Integration**.
4. Find **Vu+ Manager** in HACS and download it.
5. Restart Home Assistant.

See the [HACS custom repository instructions](https://hacs.xyz/docs/faq/custom_repositories/)
if the menu differs in your version.

### Updates and rollback

1. Back up the Home Assistant configuration and note the currently installed
   integration version. Check the feature limits before enabling any writes.
2. Download the update through the existing Vu+ Manager HACS entry.
3. **Restart Home Assistant** to load the updated Python integration and
   register all bundled frontend modules; integration reload alone is not a
   substitute when static resource registrations change.
4. Hard-refresh each dashboard browser or clear its frontend cache. An
   existing `/vuplus_manager/vuplus-manager-card.js` resource can stay in place;
   no separate entries are needed for its imported modules.
5. Check the Home Assistant logs, connection status, EPG search, timer list and
   recordings before trying opt-in actions. In Sections views, verify the
   section width and any saved card layout overrides as described below.

If an update fails, disable the integration's write options before reverting.
Restore the previous complete integration version through HACS, if available,
or restore the backed-up integration files, then restart Home Assistant and
hard-refresh browsers again. Reverting code cannot undo receiver timer/rule
changes or restore deleted recordings. Inspect the receiver after any uncertain
operation; do not treat a restart or rollback as proof that an action succeeded.

### Manual installation

1. Download this repository.
2. Copy the complete `custom_components/vuplus_manager` directory into
   your Home Assistant configuration directory so that it contains
   `custom_components/vuplus_manager/manifest.json`.
3. Restart Home Assistant.

## Configuration

1. In Home Assistant, open **Settings → Devices & services**.
2. Select **Add integration** and search for **Vu+ Manager**.
3. Enter the receiver hostname or IP address, without a URL scheme or path.
4. Select `http` or `https`, and enter the OpenWebif port. The form defaults
   to port `80`; enter the actual configured port, including for HTTPS.
5. If OpenWebif authentication is enabled, enter its username and password.
6. Submit the form. The integration checks the timer and recording lists
   before saving the connection.

Only one receiver can be configured. If stored credentials are rejected later,
Home Assistant can prompt for updated credentials.

### Enable EPG timer creation

The feature is off by default. Only enable it in the Vu+ Manager integration's
**Configure** options after independently verifying this receiver's EPG timer
API with an isolated test and confirming cleanup. The available evidence is
for one user-tested VTi/OpenWebif combination; it does not establish support
for other receivers. Administrators and standard HA users with control
permissions can create timers; read-only users cannot.
The receiver applies its configured margins and reports conflicts; conflict
behavior on the tested device remains unverified.

The integration checks the current EPG and timer list before each request and
verifies the resulting timer afterward. External receiver clients can still
race these checks. If a response or resulting state is uncertain, check the
receiver manually; do not retry blindly. An uncertain event is blocked for
the current integration session, but this in-memory block does not survive a
reload or restart.

### Enable manual timer management

The separate manual timer management option is off by default. Enable it only
after independently testing manual creation, toggling and deletion with
isolated timers on this receiver and confirming cleanup. Users with HA-wide
control permissions can use these actions; read-only users cannot. Receiver API probes succeeded on one device; the new
Home Assistant workflow still needs a separately approved device test.

Select a TV bouquet and channel in the manual timer form, and enter a name
and start and end in the displayed Home Assistant time zone. This does not
require loading EPG programs. The integration creates
the timer **disabled**; enable it separately if wanted. Ambiguous or
nonexistent local times around daylight-saving changes are rejected.
Select weekdays to create a repeating timer. Its start date must be one of
the selected days, and Home Assistant and the receiver must use the same time
zone. Recurring creation is blocked if any timer already exists on that
service; one-time creation is blocked for overlapping timers or an existing
recurring timer on that service. Conflicts involving other services still
depend on the receiver and are not verified. Check the recurring timer on the
receiver before enabling it: the Home Assistant recurring-creation workflow
has not yet been tested on the receiver, and recurring toggle/delete controls
are unavailable in the integration. Selected recurrence profiles have
separate guarded rename and one-minute-shift support as described below. An
uncertain recurring creation
blocks further creations on that service until the integration is reloaded;
check the receiver before retrying.

Enable and disable are offered only for uniquely identified future,
non-repeating manual or EPG-associated recording timers with a known idle
state. The EPG toggle is implemented and covered by local tests, but has not
been tested on the receiver; its HA acceptance remains open. Deletion is also
offered for eligible EPG-associated timers. Every operation requires
confirmation, checks fresh receiver state, and refreshes afterward. External
receiver clients can still race those checks. After an uncertain response,
check the receiver before retrying; the in-memory retry block does not survive
a reload or restart.

### Enable timer renaming

Timer renaming has its own default-off option and requires HA-wide control
permission. Enable it only after independently testing this receiver with an
isolated test timer and confirming cleanup. It is offered only for a
uniquely identified future, not-yet-running recording with an observed
property profile. Besides non-repeating default-profile timers, rename is
available for Monday-only repeating timers (enabled or disabled),
Monday-and-Wednesday repeating timers (disabled), and non-repeating disabled
timers with VPS and VPS overwrite enabled and VPS time `-1`. These additional
profiles require exactly the 35 observed fields and at most 256 log entries;
other combinations remain unavailable. Their original and new names must use
printable ASCII only. Default-profile names may also use `ÄÖÜäöüß`;
descriptions must use printable ASCII. The integration sends the
observed recurrence, description and VPS settings, checks fresh state, requires
confirmation and compares every returned timer field after renaming. Before
either rename or time change, the timer must still match the full snapshot
shown in the card; up to 256 log entries may be appended since that snapshot.
After a rename, only the requested name and appended log entries may change.
Any write error or unexpected result is uncertain: check the receiver before
retrying. The in-memory retry block does not survive a reload or restart, and external
clients can race checks. An uncertain repeating-timer rename blocks other
timer writes and recording stops on the same service until integration reload.
General editing remains unavailable; the Home Assistant rename workflow has
not yet been tested on the receiver.

### Enable timer time changes

Time changes require both the timer editing option and the separate,
default-off time-change option. Only an exact one-minute forward shift of
both start and end is implemented; arbitrary time changes are unavailable.
The shift is offered only for the eligible profiles listed above when the
receiver and Home Assistant display times match, both timestamps are
minute-aligned, no other timer exists on that service, a recurring timer's
start date is an enabled weekday, and neither endpoint crosses a local date
or daylight-saving transition. Inputs use the Home Assistant time zone;
ambiguous and nonexistent local times are rejected. The integration checks
the current timer list, same-service conflicts, the full observed profile and
the new identity. It compares all other returned fields, verifies duration
when supplied, and checks the observed derived display and scheduling
changes. Other-service tuner conflicts remain receiver-dependent, and future
recurring occurrences around daylight-saving transitions are not verified.
Isolated receiver probes demonstrated one-minute shifts for disabled manual,
enabled manual and enabled EPG timers; the Home Assistant workflow and other
profiles still require device acceptance. On any write error or unexpected
result, check the receiver before retrying; the in-memory retry block does
not survive a reload or restart.

### AutoTimer rules

The card discovers AutoTimer on demand and displays names, match text,
selected criteria, channel/bouquet counts and enabled state. The rule name
identifies the rule in the list; its match text determines what AutoTimer
searches for in the EPG. These fields can differ. An enabled rule
can create future recording timers automatically through the receiver plugin.
The integration does not run scans or provide an independent duplicate or
conflict guarantee; those behaviors belong to the plugin and its settings.

All AutoTimer writes require explicit acceptance of the **hidden VPS settings
risk**, in addition to the applicable disabled-rule management or active-rule
option. Each option defaults to off. A receiver may lose a hidden VPS
override value when VPS is disabled, including in other rules; comparing the
visible rule list cannot detect or prevent this. Enable these options only
after verifying the particular receiver and accepting that risk.

Users with HA-wide control permission can create disabled rules, edit name/match and delete disabled
rules with the disabled-rule option. The separate active-rule option enables
active creation, active-rule editing and status changes; enabled rules may
generate future recording timers. Each write requires confirmation and
checks fresh visible state. Creation inherits receiver defaults. Unknown
visible settings anywhere in the configuration block writes. Only API 1.3
and configuration format 7 are supported, but version numbers do not prove
fork compatibility. Name and match use printable ASCII without `%` because
the receiver additionally URL-decodes these fields.

Isolated disabled-rule creation, editing and cleanup were checked previously
on the receiver. The new active and expanded editing workflows have only
local test coverage; receiver and Home Assistant acceptance remain open.
On any write error or unexpected rule state, further rule writes
are blocked until integration reload. Check the receiver before reloading;
the block is in memory only. Other receiver clients can race the checks.
Rule scans remain unavailable.

### Enable recording deletion

Two independent **Configure** options enable completed recording deletion and
running recording stop/delete. Both default to off and require HA-wide control
permission. Enable them only after isolated device tests confirm the relevant
operation, trash behavior, companion-file handling and cleanup on your receiver.
Reload the integration and refresh the browser after updating the package.

The card offers **Delete recording** or **Stop and delete** only for eligible
TS recordings. Confirmations identify the title, channel and recording time,
warn that deletion may be permanent and, for running recordings, explicitly
include stopping and removing the one-time timer. Recurring running timers,
missing or ambiguous filenames and unsupported identities receive no action.
Percent signs in media paths are unsupported because of receiver URL decoding.

The server refreshes recordings and timers, validates an opaque signed identity,
and serializes the operation with timer writes. Running recordings are matched
only by the exact observed timer filename plus `.ts`. The non-repeating timer
is removed, its absence and stopped state checked, then recording identity and
timer state are checked again before receiver-managed deletion. A successful
response must be followed by absence from a refreshed recording list.

Deletion never uses `force`: the receiver's current trash policy applies.
The approved tests removed the media and observed companion files from their
source directory, with no test copies in the checked conventional trash
locations. Recovery, all image settings and all companion formats are not
guaranteed. The integration checks movie-list absence for each operation;
it does not independently inventory every companion file on every deletion.

Failures distinguish an unverified stop from **stopped, but deletion failed or
is unverified**. Any uncertain operation blocks further recording writes until
integration reload. Inspect the receiver before reloading; this guard is only
in memory. Other receiver clients can still race the checks, and OpenWebif
provides no atomic file-generation identity. The real HA dashboard-to-receiver
flow remains a separate acceptance check.

### Dashboard card

The card is bundled with the integration. **No manual resource registration
is needed in storage mode:** the integration registers its JavaScript module
when the integration entry is set up and reuses an existing matching resource.
Reload the browser after setup.

**Exception: YAML-managed dashboard resources.** Add
`/vuplus_manager/vuplus-manager-card.js` as a JavaScript module yourself; the
integration logs a warning instead of modifying YAML. This refers to how
dashboard resources are managed, not whether an individual card uses YAML.

In the dashboard editor, choose **Add card → Vu+ Manager**. If exactly one
Vu+ Manager integration is configured, it is selected automatically; otherwise
select it in the visual editor. The integration must be set up first. After
installing or updating, reload the browser so the card appears in the picker.

The manual YAML configuration remains available:

```yaml
type: custom:vuplus-manager-card
entry_id: CONFIG_ENTRY_ID
```

Automatic registration uses Home Assistant's Lovelace resource collection,
whose stability as an integration API is not guaranteed. It is tested locally
against HA 2025.4.4; target-HA installation remains to be verified. The
integration removes only the resource it created when its entry is deleted.

The same configuration is available in [examples/dashboard-card.yaml](examples/dashboard-card.yaml).
Replace `CONFIG_ENTRY_ID` with the Vu+ Manager config entry ID. For example,
an authenticated Home Assistant WebSocket client can request
`{"id": 1, "type": "config_entries/get", "domain": "vuplus_manager"}` and
use the returned `entry_id`. This is not the receiver's IP address.

#### Use the full dashboard width

The card supports **Sections** with full-section width and automatic,
content-dependent height. It has no maximum width. Its `getGridOptions()`
reports `columns: full` rather than a fixed 12-column width, so it also fills
sections spanning multiple dashboard columns. Expanding details or switching
tabs adjusts the height naturally, without fixed-height clipping.

Home Assistant controls the width of the **containing section** separately.
To use more than one dashboard column, keep **Sections** as the view type,
allow multiple columns in the view settings, then edit the section containing
the manager and increase its width. The card fills that space and follows Home
Assistant's narrower mobile layout automatically. A custom card cannot enlarge
its parent section or change dashboard settings itself.

For example, [examples/dashboard-sections.yaml](examples/dashboard-sections.yaml)
configures **one view** with a section spanning up to four dashboard columns:

```yaml
title: Vu+
path: vuplus
type: sections
max_columns: 4
sections:
  - type: grid
    column_span: 4
    cards:
      - type: custom:vuplus-manager-card
        entry_id: CONFIG_ENTRY_ID
        grid_options:
          columns: full
          rows: auto
```

Replace `CONFIG_ENTRY_ID` with the same entry ID as your existing card. In a
YAML-managed dashboard, this object belongs under `views:`; it is not a card
configuration or a complete dashboard configuration. Preserve other sections
when editing an existing view. The explicit `grid_options` above are optional
with the updated card, but also replace previously saved numeric width/height
overrides. After updating, hard-refresh the browser; if the card remains narrow,
check both its saved layout overrides and its containing section's width.

**Panel** remains an alternative for a dedicated single-card view, but is not
required. See [examples/dashboard-panel.yaml](examples/dashboard-panel.yaml).
Masonry views still assign each card a layout column. No CSS override is used
to overflow neighboring cards. See Home Assistant's
[Sections documentation](https://www.home-assistant.io/dashboards/sections/) and
[custom card sizing API](https://contributors.home-assistant.io/frontend/custom-ui/card/#sizing-in-the-sections-view).

#### Navigation and actions

The card displays status, EPG search, TV bouquet browsing, timer matches and
paginated timers and recordings in four tabs: **EPG**, **Timers**,
**Recordings**, and **AutoTimer**. Only the selected section is displayed.
EPG opens on **Current Program** and automatically loads the first TV bouquet.
Each channel has one compact timeline row; scroll horizontally when needed.
Select a program for its details and timer status, or use the channel's
ellipsis button for both observations, including very short or off-screen
programs. A line marks the current time when it falls within the window, and
only programs currently on air receive the blue background.
An REC badge identifies on-air programmes with a matching running recording;
an outlined clock/REC badge marks future programmes with a matching enabled
recording timer. Zap and disabled timers are not marked as recordings.
Badge updates use the receiver snapshot, normally refreshed every five minutes.
Recurring timers are marked only where their reported interval matches the programme.
The next program is the earliest observed candidate, not a completeness
guarantee. Missing or ambiguous data is labeled explicitly. The timer control
offers creation only when eligible. Event intervals use Home Assistant's configured time zone, with
dates on both sides when they cross midnight. Select a day or hour and load
again to browse a future window. The separate search remains available.
Switching views preserves loaded results, filters and unfinished input without
making write requests.
Selections are local to the current card, not stored in the browser.
In **Recordings**, use **Filters** to show or hide search, folder and sort
controls without changing selections or results. A dot marks an applied search,
folder or non-default sort. When sorting by date, recordings are grouped by
their local recording day on the current page. Select a row to see its
description and eligible actions alongside the list, or inline on narrow cards.

Timer and AutoTimer rows also show compact summaries and status. Select a row
to view criteria and eligible actions beside the list, or inline on narrow
cards. On narrow cards, timer and AutoTimer status use icons with accessible text.
Draft edits remain in place when switching rows, tabs or card widths,
but are discarded when the corresponding list is refreshed. Eligible deletion
controls retain their mandatory confirmations.
Search-result EPG descriptions
expand under **Details**; timeline descriptions appear in the selected
program's dialog. Capability help and rule creation are also collapsed
until requested.

#### Independent EPG search card

Add **Vu+ EPG Search** from the dashboard card picker. In its visual editor,
choose the integration and a TV bouquet, enter a title search term, select one
or more channels (or **All channels**) and choose a period of 1–365 elapsed
days or all results available from the receiver. The default is seven days.
The all-channels option also includes channels added to the bouquet later.
Each card has its own dashboard configuration.

Results are loaded when the card opens, every five minutes in the background,
and on **Refresh**. Refreshing updates the receiver timer snapshot and the
list without reloading the dashboard; expanded descriptions remain open.
If a background refresh fails, the previous results remain visible, an error
is shown, and timer actions are unavailable until a successful refresh. There
is no automatic timer creation. Only future title matches in the selected
bouquet and period are shown, grouped by the broadcast date in Home Assistant's
time zone. Search results depend on the receiver's available EPG and may be
incomplete.

When available, program descriptions are shown as a single-line preview;
additional or truncated text can be expanded.

Each result displays its timer status. Eligible timer creation and removal
require the respective administrator options, a user with control permission,
fresh data and confirmation. Removal is offered only for a uniquely matched
future, idle, non-repeating timer. If its event ID differs, the timer must
fully cover the program. The confirmation shows the actual timer and its
start and end; removing it also affects any other programs it covers.
Running, recurring or ambiguous timers are not removed from this card. If an
action outcome is uncertain, check the receiver before retrying.

For YAML dashboards the same card can be configured as:

```yaml
type: custom:vuplus-search-card
entry_id: CONFIG_ENTRY_ID
query: News
bouquet: RECEIVER_BOUQUET_REFERENCE
days: 7
# Omit services (or use null) for all channels, including newly added ones.
services:
  - RECEIVER_SERVICE_REFERENCE
```

Use the visual editor to select receiver-provided references. Set `days: 0`
for all receiver-provided future results; `services: []` is invalid.

Eligible users open **Create manual timer** in the Timers tab to use
a modal form. Closing it or pressing Escape sends no request and retains the
draft until the card is recreated. Optional weekday recurrence is expandable;
selected weekdays are revealed when reopening the dialog. Validation errors
leave the form open; verified creation closes it. Destructive confirmations
and all existing capability and receiver-safety checks remain in effect.

Arrow Left/Right and Home/End navigate the tab groups. The dialog keeps keyboard
focus inside it and returns focus to its opener when closed. Navigation adapts
to the card width, including narrow cards in desktop dashboards; controls have
44-pixel minimum touch heights. Connection status and action feedback remain
visible above the tabs, including uncertain or partially failed operations.

The visual layout uses icon tabs with an accent underline, outlined count
chips, grouped filter controls and consistently spaced list rows. Timer, EPG
and AutoTimer states appear as text badges separate from their metadata.
Color supplements the text rather than replacing it. The connection indicator
is neutral while loading, green for a fresh connection and red for stale/error
status. Stale timer badges do not use the active-state color. All colors follow
the current Home Assistant theme, with responsive spacing based on card width.
Decorative icons are bundled inline; no external icon service is used.

After installing this UI update, **restart Home Assistant once** to register the
new bundled layout module, then hard-refresh the dashboard browser. No extra
Lovelace resource entry or card configuration is needed.

Browsing offers two-hour windows starting
in two-hour increments over the next seven days. These are elapsed hours and can differ
from the same local time on a later day at a daylight-saving transition.
Radio browsing is an optional read-only feature; the tested receiver returned
no Radio EPG events, so support remains unverified. When the option is off,
the Radio selector and Radio EPG results are unavailable, and EPG search only
returns services verified through TV bouquets. Browse capability is checked
against the configured receiver and may fail visibly on unverified images.
When enabled for a verified receiver, users with control permission can confirm creation
from an eligible EPG result and use the separately enabled supported timer and
recording actions described above. Use **Refresh** to reload the displayed
status and lists. Default read-only lists use the latest coordinator snapshot;
selected recording folders and eligible recording-action lists
are fetched on demand. For YAML-managed dashboard resources, see the
[Home Assistant resource instructions](https://contributors.home-assistant.io/frontend/custom-ui/resources/).
The card uses English by default and switches to German when the Home Assistant
interface language is German.

### Security

HTTP sends Basic authentication credentials unencrypted over the network. Use
HTTPS with a certificate trusted by Home Assistant when available. Credentials
are stored in the Home Assistant config entry and are not returned by the
integration's WebSocket commands. Recording filesystem paths are not returned
by the recording list command.

## Using the current API

These commands are intended for developers or custom clients. Send
them through an authenticated Home Assistant WebSocket connection, including
the normal request `id`. Replace `CONFIG_ENTRY_ID` with the integration's
config entry ID; it is not the receiver's IP address.

### Status

```json
{"id": 1, "type": "vuplus_manager/status", "entry_id": "CONFIG_ENTRY_ID"}
```

The result includes `available`, `stale`, `last_success`, and capability
information. A stale result indicates that the most recent refresh failed.

### EPG search

```json
{"id": 2, "type": "vuplus_manager/epg/search", "entry_id": "CONFIG_ENTRY_ID", "query": "Formula 1"}
```

Results include Unix start and end timestamps and `timer_status`: `active`,
`disabled`, `none`, or `unknown`. A stale timer snapshot or insufficient
matching information results in `unknown`. The search runs on demand and does
not create timers. If a repeating timer for the same channel cannot be matched
directly, its later occurrences are not calculated; the status remains
`unknown` and EPG timer creation is blocked rather than assuming no conflict.

### Create EPG timer

The control-authorized `vuplus_manager/timer/create` command requires `entry_id`,
the original search `query`, `sref`, `event_id`, `begin_timestamp`,
`end_timestamp`, and `confirm: true`. It rechecks the event and timer list
and returns success only after the resulting active timer is observed. A
receiver rejection or an uncertain result is returned as an error. This
action has not yet been tested end-to-end from the Home Assistant card on a
real receiver. For events found by browsing, the card uses the event title as
the fresh EPG search query; if the receiver cannot find the event again,
creation is refused.

### Browse TV EPG

```json
{"id": 5, "type": "vuplus_manager/epg/bouquets", "entry_id": "CONFIG_ENTRY_ID", "kind": "tv"}
{"id": 6, "type": "vuplus_manager/epg/browse", "entry_id": "CONFIG_ENTRY_ID", "kind": "tv", "bouquet": "RECEIVER_BOUQUET_REFERENCE", "day_offset": 0, "hour_offset": 2}
```

Select a bouquet reference returned by the first command. `day_offset` is
`0` to `6` elapsed days. The optional `hour_offset` is an even number from
`0` to `22` and defaults to `0`; the requested window is two hours.
The response contains receiver services, events overlapping the window,
timer match state and freshness. Unexpected service identities or invalid
receiver responses produce an error. Support for other receiver images and
radio EPG remains unverified.

The card uses `vuplus_manager/epg/current` with `start_timestamp` (`"now"` or a
Unix timestamp for a future even-hour slot within the next seven HA-local
calendar dates). Its date and time selectors use the Home Assistant time zone.
The command reads three two-hour windows and returns all observed events per
channel for a six-hour timeline. Missing or overlapping guide data is flagged;
`bounded` coverage does not guarantee a complete schedule. Repeated clock
times at daylight-saving changes are distinguished by UTC offset. The older
offset-based `epg/current` and `epg/browse` interfaces remain available.

### Recording list

```json
{"id": 3, "type": "vuplus_manager/recordings/list", "entry_id": "CONFIG_ENTRY_ID", "query": "", "sort": "date_desc", "offset": 0, "limit": 50}
```

`query` and `service` are optional; `service` matches the receiver's service
name exactly. Sort values are `date_desc` (default), `date_asc`, and `title`.
The default page size is 50 and the maximum is 100. The response includes
`recordings`, `services`, `total`, `offset`, `stale`, `last_success`, and
`actions_uncertain`. Without a folder ID, it normally queries the periodically
polled default snapshot. Users with enabled recording actions receive
fresh recording/timer checks and eligible entries include `action` and
`action_token`; no paths or raw receiver recording references are returned.

Use `vuplus_manager/recordings/folders` with `entry_id` to discover configured
locations. Pass a returned opaque `folder_id` to `recordings/list` for a fresh
directory query, or to `recordings/folders` to discover that directory's
bookmarks. Only receiver-supplied folders are accepted; raw paths are never
accepted from the browser or exposed in the response. Folder IDs expire on
integration reload. Unsupported folder navigation reports an error without
removing access to the default snapshot.

### Recording actions

The control-authorized `vuplus_manager/recordings/manage` accepts `entry_id`, `action`
(`delete` or `stop_delete`), the current `action_token` as `token`, and
`confirm: true`. Include the same `folder_id` when acting in a selected folder.
The corresponding independent option must be enabled. Success returns
`outcome: "deleted"` and `stopped`; errors use `recording_stop_uncertain`,
`recording_stopped_delete_failed`, or `recording_uncertain` for uncertain
mutations. Never retry automatically after these errors.

### AutoTimer API

`vuplus_manager/autotimer/list` accepts `entry_id` and reports the detected API
and configuration versions, path-free rule metadata and management
availability. Missing or invalid plugin APIs produce an explicit unavailable
error, not an empty rule list.

The control-authorized `vuplus_manager/autotimer/manage` requires `entry_id`, `action`
(`create`, `edit`, `delete`, `toggle`) and `confirm: true`. Create and edit
require `name` and `match`; edit, delete and toggle require the current
rule `token`. Creation accepts an optional boolean `enabled`, defaulting to
false. Both capability options and the VPS-risk acceptance are default-off.

### Timer list

```json
{"id": 4, "type": "vuplus_manager/timers/list", "entry_id": "CONFIG_ENTRY_ID", "offset": 0, "limit": 50}
```

The response contains bounded timer display metadata, `total`, `offset`,
`stale` and `last_success`; receiver paths and timer mutation identifiers
are excluded. The default page size is 50 and the maximum is 100. `enabled`
can be `true`, `false` or `null` when the state cannot be determined.
Weekday bitmasks are displayed dynamically; not every combination has been
verified on the target receiver. Eligible users may also receive
opaque action tokens when the relevant option is enabled.

## Troubleshooting

- **Cannot connect:** Check that OpenWebif is running and reachable from Home
  Assistant, and that the host, protocol, and port are correct. For HTTPS,
  check certificate trust.
- **Authentication failed:** Check the OpenWebif credentials and complete
  reauthentication if prompted.
- **No results:** Check that the receiver has EPG data or recordings in its
  default recording directory. An empty successful search is different from
  an API error.
- **Data is stale:** The most recent polling attempt failed. Check receiver
  availability and the Home Assistant logs under **Settings → System → Logs**.

For unresolved problems, open an [issue](https://github.com/sschoene/vu-plus-manager/issues)
with the Home Assistant, integration, receiver image, and OpenWebif versions
and relevant error details. Remove passwords, tokens, private addresses,
recording paths, and other personal data before sharing logs.

## Development

Create the test environment with Python 3.13, then run the suites from the
project directory (Node 24 is also required):

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
node --test tests/frontend/*.test.cjs
.venv/bin/python -m scripts.validate_release
```

The [test requirements](requirements-test.txt) pin the HA test plugin, which
pins Home Assistant 2025.4.4, pytest and its fixture plugins. This fixes the
tested baseline, not every transitive dependency. There is no npm installation
or frontend build step; the integration ships its JavaScript modules directly.

GitHub Actions runs Python/Node tests, package/syntax checks, official HACS
validation and Hassfest on pull requests and pushes to `main`. A separate
**Prepare release draft** workflow can only be started manually on `main`;
it reuses all checks and creates a draft at the tested commit, never a
published release. Version changes are normal reviewed commits, not automated
edits to `main`. See [the maintainer release guide](docs/releasing.md) for
version formats, initial beta releases, required GitHub repository description
and topics, manual publishing and rollback.

The current validation evidence and remaining gaps are recorded in
[docs/runtime-validation-report.md](docs/runtime-validation-report.md).
Prepared receiver API checks and safety instructions are available in
[bruno/README.md](bruno/README.md).

### Release acceptance

On 2026-12-07, local checks at commit `4c39645` passed **313 Python tests**,
**97 Node tests** (including release safety) and source-package validation.
They include authenticated Home Assistant test WebSockets, local receiver
HTTP stubs and bundled frontend delivery. These checks are not production
acceptance.

The [GitHub validation run](https://github.com/sschoene/vu-plus-manager/actions/runs/47906936979)
passed Python/frontend/package checks, Hassfest and HACS for commit `fc7e131`.
That commit predates `4c39645`; all checks must pass again for the exact
release commit.

The validation runtime is Python **3.13.0**, Home Assistant **2025.4.4**,
`pytest-homeassistant-custom-component` **0.13.236** and Node **24.22.1**.
The user-reported target **HA 2026.11.3** has not been tested by this local
suite. A fresh HACS installation, a repeat update of the current package,
validation of the release commit, and real-HA desktop/mobile journeys through
to the receiver remain outstanding. Prior successful HACS updates and isolated
receiver probes do not replace those checks.

Saved searches and their unresolved per-user storage decision are deferred
to Phase 7, not silently implemented with browser storage or a new database.
Release-wide signoff is still pending; see
[receiver acceptance](docs/device-acceptance.md) for the remaining boundaries.

## License

Copyright (c) 2026 Vu+ Manager contributors.

Licensed under the [GNU General Public License, version 3 only](LICENSE)
(SPDX: `GPL-3.0-only`).
