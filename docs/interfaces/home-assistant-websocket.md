# Home Assistant WebSocket API

These are Home Assistant WebSocket commands, not standalone HTTP endpoints.
Use an authenticated Home Assistant connection and the standard HA message
envelope. All commands require `type` and the Vu+ Manager config entry's
`entry_id`; `id` is the HA request correlation number. The integration
currently supports one configured receiver. Read commands are available to
authenticated HA users; mutations require an active user with control
permission for all HA entities and the relevant default-off integration option.
Standard HA users and administrators qualify; read-only users and users with
only partial entity control do not. Integration options remain administrator-managed.

For example, an EPG search request and a synthetic successful response are:

```json
{"id": 1, "type": "vuplus_manager/epg/search", "entry_id": "CONFIG_ENTRY_ID", "query": "Example"}
```

```json
{
  "id": 1,
  "type": "result",
  "success": true,
  "result": {
    "events": [{
      "id": 123,
      "sref": "SERVICE_REFERENCE",
      "sname": "Example channel",
      "title": "Example programme",
      "shortdesc": null,
      "longdesc": null,
      "begin_timestamp": 1900000000,
      "end_timestamp": 1900003600,
      "timer_status": "none",
      "timer_create_available": false
    }],
    "timers_stale": false,
    "timer_create_available": false,
    "service_kind_verification_failed": false,
    "timers_last_success": "2030-03-17T17:00:00+00:00"
  }
}
```

The example uses invented identifiers and times. HA validation and application
errors use the standard result envelope with `success: false` and an `error`
containing a code and message. Clients must not infer success from the absence
of a displayed item or automatically retry an uncertain write.

## Conventions and shared data

- Command names below are relative to the `vuplus_manager/` prefix. All
  listed parameters are in addition to `id`, `type` and `entry_id`. Required
  parameters are marked **R**; all others are optional.
- Unix timestamps are integer **seconds**, not milliseconds. Manual timer
  creation and rescheduling instead accept local minute strings
  `YYYY-MM-DDTHH:MM` in the Home Assistant time zone. See
  [time semantics](safety-and-evidence.md#time-and-recurrence).
- `ref`, `sref`, event identifiers and action tokens are receiver- or
  session-derived values, not constants. Read fresh values and pass them
  unchanged. Do not construct or share real references or tokens.
- EPG event fields are `id`, `sref`, `sname`, `title`, `shortdesc`,
  `longdesc`, `begin_timestamp`, `end_timestamp` and `timer_status`.
  Descriptions and service name can be `null`; timer status is `active`,
  `disabled`, `none` or `unknown`. A stale timer snapshot forces `unknown`.
- A named bouquet or service is `{"ref": "...", "name": "..."}`.
  Returned arrays may be empty; that alone does not establish receiver
  support or complete EPG coverage.
- `offset` defaults to 0; `limit` defaults to 50 and is bounded to 1–100.
  Both are integer-coerced. `total` is the count before pagination.
- Timer, recording and AutoTimer mutations require `confirm: true`. Receiver
  channel switching instead requires `wake_confirmed: true` only when the
  receiver is in standby; switching an already active receiver is immediate.
  Independent receiver standby control requires `confirm: true`.

## Status and EPG

| Command | Parameters | Result |
|---|---|---|
| `status` | None | `available`, `radio_enabled`, `stale`, `last_success` (ISO timestamp or `null`), and `capabilities`, keyed by capability name with `available` and `reason`. |
| `receiver/status` | None | Fresh `standby` boolean, `control_available` for channel switching and `power_control_available` for standalone standby control. Unreachable or invalid power state is an error, not standby. |
| `receiver/power` | **R** `expected_standby` boolean, `confirm` boolean | With the separate `enable_receiver_power` opt-in, change the confirmed standby state and return the verified new `standby` boolean. A changed state is rejected before the write. |
| `receiver/record_now` | **R** `bouquet`, `sref`, `event_id`, `begin_timestamp`, `end_timestamp`, `confirm` | With the separate `enable_instant_recording` opt-in, record a uniquely verified live TV event only if the receiver is already on that service. Returns `outcome: "recording"` after verifying the newly running timer. |
| `receiver/zap` | **R** `bouquet`, `sref`, `event_id`, `begin_timestamp`, `end_timestamp`, `wake_confirmed` boolean | Switch the uniquely verified currently airing TV event; wake from standby only when explicitly confirmed. Returns `outcome: "switched"` only after checking the current receiver service. |
| `epg/search` | **R** `query`: trimmed nonempty string, max 200 | `events` (each has `timer_create_available`), `timers_stale`, `timers_last_success`, `timer_create_available`, `service_kind_verification_failed`. |
| `epg/bouquets` | **R** `kind`: `"tv"` or `"radio"` | `bouquets`: named references. Radio requires the `include_radio` option. |
| `epg/services` | **R** `bouquet`: receiver-provided TV bouquet reference, 1–512 characters | `services`: named references. The bouquet is revalidated against TV bouquets; this remains the manual-timer service list. |
| `epg/browse` | **R** `kind`, `bouquet`, `day_offset`; optional `hour_offset` | `services`, `events`, `start`, `end`, `timers_stale`, `timer_create_available`. Radio requires the `include_radio` option and is read-only. |
| `epg/current` | Either `kind`, `bouquet`, `day_offset`, optional `hour_offset`; or `kind`, `bouquet`, `start_timestamp` | `programs`, `start`, `end`, `coverage`, `timers_stale`, `timer_create_available`, `receiver_control_available`, `instant_record_available`. Radio requires the `include_radio` option and is read-only. |

Receiver switching requires HA-wide control permissions, fresh integration
data and the default-off `enable_receiver_control` option. The backend
revalidates TV bouquet membership, a unique current event and the actual
standby state. If standby begins after the client reads the state, it rejects
the request rather than waking without confirmation. A wake or switch that
cannot be verified blocks further receiver-control writes until reload;
inspect the receiver first. Concurrent changes made outside the integration
cannot be made atomic. Deep standby and wake from complete power-off are not
supported. Standalone standby control uses the same lock and uncertainty
guard as channel switching.

The dashboard offers EPG timer creation rather than a separate instant
recording button. `receiver/record_now` remains available to WebSocket
clients with its independent opt-in. Creating a timer for an already airing
event has local stub coverage, but whether it immediately starts recording
has not been verified on the receiver. OpenWebif `recordnow` acts on the
receiver's current service, not an explicitly supplied EPG service. The
integration checks the selected event,
current service and existing timers immediately before the request, then
compares the returned timer and the freshly running timer with the selected
event. An external channel change can still race the checks; an unexpected
or unverified result blocks further recording writes until reload.

Native MoviePlayer actions use receiver-derived recording identities and
fresh `/api/statusinfo` filename checks. The receiver does not report the
pause state; a successful remote command confirms only that the command was
accepted. Another receiver client or an on-screen dialog can still race or
intercept commands. No command is retried automatically.

On 2026-12-13 the underlying wake, event validation and channel switch were
checked directly against one receiver with separate write approvals, and
standby was restored. The WebSocket and dashboard path itself has not yet
been accepted against that receiver.
An isolated Home Assistant test subsequently exercised `epg/current` and
`receiver/zap` through the real OpenWebif HTTP client against a local receiver
stub: unconfirmed standby wake was rejected, confirmed wake and switching
succeeded, an on-state switch required no wake, and a future event was
rejected. A simulated browser check covered the corresponding UI choices.
The installed Home Assistant instance returned `unknown_command` for
`receiver/status`, so it was not running this implementation; its integration
also reported stale receiver data. Real dashboard-to-receiver acceptance
remains open.

An `epg/search` or `epg/current` TV event may also contain an opaque `timer_delete_token` for
`timer/manage` deletion and `timer_delete_details` containing the timer's
`name`, `begin` and `end` (Unix seconds) for confirmation. These are included
only for an authorized user with timer management enabled, fresh data, a
verified TV service and one unambiguously matched, future, idle, non-repeating
timer. A timer with the same nonzero event ID must overlap the program;
otherwise it must fully cover the program, including for manual timers.
Uncertain or duplicate timers yield no token. For an EPG deletion,
`timer/manage` accepts `epg_event` with the event's `sref`, `id`,
`begin_timestamp` and `end_timestamp`, and rechecks the association against
the current receiver timer list before deleting. The existing management
command also revalidates the token and receiver state.
The timeline read-path tests cover permissions, radio, freshness, duplicate
and ineligible timers; deletion tests verify revalidation before a write.

For legacy offset requests, `kind` is `"tv"` or `"radio"`, `day_offset` is an integer 0–6
and `hour_offset` is one of 0, 2, …, 22, default 0. They are elapsed offsets
from request time, not local calendar boundaries. Browse returns overlapping
events for one two-hour window. Current reads up to four sequential two-hour
windows, without starting a window beyond the maximum allowed offset.
For `epg/current`, `start_timestamp` instead accepts `"now"` or an integer Unix
timestamp corresponding to an even whole hour on one of the next seven calendar
dates in the Home Assistant time zone. Fixed timestamps must not be in the past.
This form cannot be combined with offsets and reads exactly three successive
two-hour windows, including at the end of the date range. The six-hour duration
is elapsed time; local clocks may jump or repeat at daylight-saving transitions.
`radio_enabled` defaults to `true` for entries without an explicitly stored
option. When Radio is disabled, EPG search returns only events whose service
references are verified in the receiver's TV bouquets; it fails with
`epg_filter_failed` rather than returning unclassified results if that check
cannot be completed. Timer creation is read-only for Radio events: each search
event's `timer_create_available` is true only for an individually verified TV
service and an otherwise eligible control-authorized request. If optional TV
verification fails while Radio is enabled, search results remain available but
timer creation is disabled and `service_kind_verification_failed` is true.
Radio EPG data is unverified and may be empty; radio browsing routes do not
offer EPG timer creation. Manual timer services and creation remain TV-only.

Each current-program row contains `service`, `current`, `next`,
`current_status`, `next_status` and `events`, an ordered, deduplicated list of
all observations in the queried windows with individual timer statuses.
Events may be `null`; `current_status`
is `available`, `incomplete` or `ambiguous`, and `next_status` is
`candidate`, `incomplete` or `ambiguous`. `coverage` is `"bounded"`: the
next event is an observed candidate, not a guarantee of complete guide data.
Receiver failures and invalid service/window data fail the request rather
than proving an empty guide.

Events from both window commands have a `recording` field: `true` only for
an on-air event matched to a running, enabled recording timer, `false` when
no such timer was observed, and `null` when the timer snapshot is stale.
Matches require the same service and overlapping timer interval, plus the
event ID or full event coverage. A zap timer or merely scheduled timer does
not qualify.

Events also have `scheduled_recording`: `true` for a future event matched to
an enabled, non-cancelled recording timer in waiting, prepared or running
state, `false` when none was observed, and `null` for a stale snapshot.
Matching uses the same service, interval and event-identity rules as the
running indicator. Recurring timers are matched only against their reported
interval; later occurrences are not projected.

The card selects real dates and two-hour clock slots in the HA time zone,
offers a separate current-time choice for today, excludes past slots, skips
nonexistent DST times and distinguishes repeated times by UTC offset. It clips
timeline bars to the six-hour window. An on-demand channel dialog retains access
to every observed event, including overlapping or short events, and reports
gaps or overlaps. Tests cover the range edge, midnight, DST folds and gaps,
multi-event rows and timer statuses. A red REC badge marks ongoing recordings,
and an outlined clock/REC badge marks future scheduled recordings;
the card refreshes badges across the selected six-hour window every minute without
closing dialogs. The receiver snapshot is normally polled every five minutes,
so changes can be delayed. If the selected start has passed, refresh uses a
six-hour window starting now. Stale data, missing events or a failed refresh hides affected badges and
displays a notice. Frontend regression tests also verify that a
rendering failure clears partial EPG, timer, recording and AutoTimer lists
instead of leaving their action controls visible.

Status capability names are `epg_search`, `bouquets`, `timed_epg`,
`timer_create`, `manual_timer_create`, `timer_toggle`, `timer_edit`,
`timer_delete`, `recording_folders`, `recording_delete`, `recording_stop`
and `autotimer`. Availability combines observed support or configured
options depending on the capability; it is not a universal compatibility or
per-item authorization guarantee. Inspect the specific list response and
action token before offering a mutation.

## Timers

| Command | Parameters | Result and restrictions |
|---|---|---|
| `timers/list` | Optional `offset`, `limit` | `timers`, `total`, `offset`, `stale`, `last_success`, `management_available`, `edit_available`, `reschedule_available`. Per-timer edit fields include `edit_token` or `edit_unavailable_reason`; one-minute shifts use `shift_minute_allowed` and `reschedule_unavailable_reason`. |
| `timer/create` | **R** `query`, `sref`, `event_id`, `begin_timestamp`, `end_timestamp`, `confirm` | `{"outcome":"created","message":"..."}`. Event must still be uniquely found by the supplied search, belong to a verified TV bouquet, and not have an existing or uncertain timer. Requires EPG timer creation opt-in; non-TV services return `service_not_tv`. |
| `timer/manual_create` | **R** `bouquet`, `sref`, `name`, `begin`, `end`, `confirm`; optional `repeated` | `{"outcome":"created_disabled"}`. Requires timer management opt-in and a currently listed TV service. |
| `timer/manage` | **R** `action`: `"toggle"` or `"delete"`; `token`, `confirm` | `{"outcome":"toggled"}` or `{"outcome":"deleted"}`. Requires timer management opt-in. Toggle is limited to uniquely identified future, idle, non-repeating recording timers, including EPG-associated timers; the full timer snapshot and all non-status fields are rechecked before and after the write. |
| `timer/rename` | **R** `token`, `name`, `confirm` | `{"outcome":"renamed"}`. Requires timer edit opt-in. |
| `timer/reschedule` | **R** `token`, `begin`, `end`, `confirm` | `{"outcome":"rescheduled"}`. Requires both timer edit and timer reschedule opt-ins. |

`query` and `name` are trimmed strings of 1–200 characters. EPG creation
requires a nonnegative integer `event_id`, integer timestamps and a nonempty
`sref` up to 512 characters. Manual creation accepts a 1–512 character
bouquet and service reference and a `repeated` integer mask 0–127, default 0.
Regression tests cover non-overlapping existing timers whose non-repeating
value is represented as `0`, `false` or `"0"`: these do not change the
requested recurrence of the new timer.
Rescheduling and manual creation reject ambiguous or nonexistent local
times, past/near-future starts and invalid intervals. Rename permits printable
ASCII and, for the default profile only, `ÄÖÜäöüß`.

A timer item contains `title`, `service`, `begin`, `end`, `enabled` and
`repeat`; individual values may be `null`. Depending on authorization,
options, freshness and eligibility it may also contain `action_token`,
`delete_token` and/or `edit_token`. Use the token corresponding to the
requested action; availability flags alone do not guarantee that any given
timer is eligible. `action_token` is for toggle, `delete_token` for delete,
and `edit_token` for rename. `reschedule_allowed` is false: arbitrary time
changes are unavailable. Eligible profiles may instead have
`shift_minute_allowed: true`, which permits shifting both timestamps forward
by exactly 60 seconds under the separate global option and fresh pre-write
checks. The entire snapshot is validated and checked for duplicate identities even
when action tokens are calculated only for the requested page.
`rename_ascii_only` indicates the stricter naming rule for extended profiles.
`edit_unavailable_reason` is `running`, `recurrence`, `uncertain` or
`unverified_profile`. `reschedule_unavailable_reason: "one_minute_only"`
explains that no general time editor is available.

Toggle and delete are limited to future, idle, non-repeating recording timers.
Toggle and delete support eligible manual and EPG-associated timers in the
local implementation; EPG toggle behavior on the target receiver and the
Home Assistant-to-receiver workflow remain unaccepted. Rename additionally
supports the selected repeating
and disabled VPS profiles described in the README, with exactly 35 observed
fields and at most 256 log entries. General rescheduling is unavailable for
all profiles. The one-minute forward shift is available only for verified
eligible profiles, with minute-aligned times, no other
timer on the service, matching receiver and HA display times, an eligible
weekday for recurrence and unambiguous local times without date or offset
transitions at the endpoints. These conditions are rechecked before writing.
Future recurring occurrences around daylight-saving transitions are not verified.
Receiver state is rechecked before and after writes. General editing remains
unavailable. The edit token covers the complete timer object; a fresh read
must match it except for up to 256 appended log entries. Request a new list
and review it before retrying if the snapshot changed.
For renames, the post-write check compares all returned fields against the
fresh pre-write object, except the requested name and append-only logs.
For time changes, it also compares the other returned fields, verifies
duration if supplied, and checks the observed display, preparation and
next-activation changes. Only the exact one-minute shift is implemented.

## Recordings

| Command | Parameters | Result |
|---|---|---|
| `recordings/folders` | Optional `folder_id`: opaque 64-character lowercase hex ID | `folders`: `{"id":"...","name":"..."}`. With an ID, discovers that receiver folder's bookmarks as well as configured roots. |
| `recordings/list` | Optional `folder_id`, `query` (trimmed, max 200), `service` (1–200 characters), `sort` (`date_asc`, `date_desc`, `title`; default `date_desc`), `offset`, `limit` | `recordings`, `total`, `offset`, `services`, `actions_uncertain`, `playback_uncertain`, `playback_status_error`, `stale`, `last_success`. |
| `recordings/manage` | **R** `action`: `"delete"`, `"stop_delete"` or `"stop"`; `token`, `confirm`; optional `folder_id` | Deletion returns `outcome: "deleted"`; standalone stop returns `outcome: "stopped"` and retains the recording. Each action has a separate opt-in. |
| `recordings/playback` | **R** `action`: `"start"`, `"pause"`, `"resume"` or `"stop"`; `token`, `confirm`; optional `folder_id` | Start returns `outcome: "selected"` after the receiver reports the selected file. Other actions return `outcome: "command_sent"` and `same_recording`, not a verified pause/play/stop state. |

Folder IDs must come from the current `recordings/folders` result; arbitrary
paths and unknown IDs are rejected. Recording items expose `title`,
`description`, `service`, `recording_time` and `length`, each potentially
`null`. Eligible items may also contain `action` and `action_token` for
deletion and a separate `stop_token` for standalone stopping.
Eligible completed recordings may include a `playback_token` and
`playback_active`, which only means that the receiver reports the selected
file. The card sends playback actions on click without a confirmation dialog;
WebSocket requests still require `confirm: true`. Playback requires the
separate `enable_recording_playback` opt-in, control permission and an awake
receiver. Start refuses an already active
recording, and subsequent commands recheck the selected file. An uncertain
write blocks playback until integration reload; inspect the receiver first.
Pass the same folder ID used for the listing when managing a folder item.
Relative receiver bookmarks are resolved against the selected directory;
unsafe or invalid bookmarks fail folder discovery instead of falling back to
the default recording snapshot.
Only verified TS recording identities are eligible; a running recording
must have a unique eligible non-repeating timer association.

## AutoTimer

| Command | Parameters | Result |
|---|---|---|
| `autotimer/list` | None | `rules`, `config_version`, `api_version`, `plugin_version`, `management_available`, `activation_available`, `active_create_available`, `risk_acknowledged`, `compatible`, `uncertain`. Versions may be `null`. |
| `autotimer/manage` | **R** `action`: `"create"`, `"edit"`, `"delete"` or `"toggle"`; **R** `confirm`; `name`, `match`, `enabled`, `token` as described below | `{"outcome": action}`. Requires control authorization, risk acceptance and the applicable capability option. |

Each public rule includes `id`, `name`, `match`, `enabled`, `criteria`,
`filters`, `service_count`, `bouquet_count`, and `has_other_settings`.
`criteria` is a subset of rule attributes; filters contain `kind`, `field`
and `value`. Destinations and raw service references are not exposed. An
eligible rule may include an opaque `token` and has `edit_available`,
`toggle_available` and `delete_available` capability booleans.
AutoTimer channel-name discovery skips Radio bouquet lookups when
`include_radio` is disabled. This option only controls this integration's
Radio EPG feature; it does not disable or modify rules already configured in
the receiver's AutoTimer plugin.

Create requires `name` and `match`; `enabled` is an optional boolean defaulting
to `false`. Edit requires both strings and the rule token; delete and toggle
require the token. Name and match are trimmed printable ASCII strings of
1–200 characters without `%`. Delete applies only to disabled rules. Toggle
is unavailable when the existing name or match contains `%`. All writes are
blocked for unrecognized API/configuration profiles, including unknown
settings in other rules. Visible state is rechecked, but the
[hidden VPS limitation](openwebif-autotimer.md#autotimer-xml-endpoints-used)
cannot be verified by the list. Rule scans are not provided.

## Common failures

Examples of application error codes include `not_found`, `invalid_bouquet`,
`invalid_folder`, `invalid_time`, `invalid_name`, `timer_exists`,
`timer_changed`, `timer_stale`, `timer_unavailable`, `service_not_tv`,
`epg_filter_failed`, `timer_rejected`,
`timer_uncertain`, `timer_uncertain_found`, `recording_changed`,
`recording_uncertain`, `recording_stop_uncertain`,
`recording_stopped_delete_failed`, `autotimer_changed`,
`autotimer_unavailable` and `autotimer_uncertain`. This is not an exhaustive
list. Schema and authorization failures can also be returned by Home
Assistant. Treat uncertain and partial results as requiring receiver-side
inspection, not as success or permission to retry.
