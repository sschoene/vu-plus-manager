# Receiver Acceptance

Status: **Not completed overall**. Individual approved receiver probes are
recorded below; overall Home Assistant dashboard-to-receiver acceptance remains
open. Later phase sections supersede earlier historical availability statements.

On 2026-12-04, the user requested administrative closure of Phase C with
documented open points. This does not constitute overall receiver acceptance;
unverified workflows below remain unaccepted.

On 2026-12-03 the user accepted closing plan B with its documented timer
profile restrictions and deferring real HA acceptance. This decision does not
establish dashboard-to-receiver behavior or complete the all-timer editing goal.

## Read-only release preflight (2026-12-07)

- On the test system running Home Assistant 2026.11.3, the manager refreshed
  its receiver snapshot and listed 24 default-folder recordings, zero timers
  and four AutoTimer rules. EPG timeline details and an AutoTimer rule's
  details opened successfully. A recording title search returned three
  matches; clearing it restored the full list.
- Selecting either configured recording folder produced a loading error and
  a folder-navigation warning. Subsequent read-only WebSocket requests again
  failed to list both folders after approximately 15–16 seconds. Folder
  discovery for one root also failed after about 16 seconds; discovery for
  the other succeeded after about 10 seconds. The cause was not established.
  The default folder was restored and its 24 recordings were visible.
- The independent search card initially failed to load bouquets, then returned
  one matching event after a manual refresh. At a simulated 390-pixel viewport,
  this card had no horizontal overflow. Intermittent failures have not been
  diagnosed.
- The local five-minute search-card refresh was not deployed and was not
  tested on this system. No receiver timers, recordings or AutoTimer rules
  were modified during the read-only preflight. Fresh installation, update
  and restart were not exercised; the overall release acceptance remains open.

## Approved manual timer release check (2026-12-07)

- With separate approval for creation and cleanup, the card created one
  disabled, non-recurring five-minute test timer on Das Erste HD. The card
  reported creation verified; the HA timer list showed the intended name,
  channel, interval and disabled state.
- The exact test timer was then deleted through the card, which reported
  verification. A fresh HA timer-list request showed zero timers, matching
  the initial list. No recording or AutoTimer rule was changed.
- This confirms only the observed timer profile and does not establish
  behavior for recurring, active or other receiver timer profiles.

## Historical acceptance record: AutoTimer dashboard check (2026-12-04; earlier plan C4)

- The real HA card listed four enabled rules and reported AutoTimer API 1.3.
  One separately approved, uniquely named disabled test rule was created and
  the card reported verification. A receiver read confirmed exactly one
  matching rule, with the intended match text and disabled state.
- An independent serialized-XML fingerprint comparison showed a mismatch for
  one existing rule between the initial and post-create snapshots. The cause
  was not established; the integration reported its own immediate pre/post
  verification successful. The edit test was suspended.
- With separate approval, only the disabled test rule was deleted through
  the card, which reported verification. A receiver read found it absent and
  the four remaining serialized rule fingerprints matched the initial
  snapshot. This does not explain the intermediate mismatch.
- The receiver's rule XML contained service references but no populated
  service names for the observed rules. The two distinct references did not
  match services returned by the four TV bouquets. A clear channel-name
  summary needs a verified resolution method; reference values must not be
  shown as names. Editing an existing receiver-managed disabled rule remains
  open.
- In a separate approved probe, the card created a uniquely named disabled
  test rule with search text `VU-MANAGER-C4-EDIT-PROBE`, edited only that
  text to `VU-MANAGER-C4-EDIT-UPDATED`, and reported both operations verified.
  The rule had no sender or bouquet filters. After separate cleanup approval,
  the card reported it deleted; the list returned to the four original rules.
  This verifies only a disabled synthetic search-text edit, not editing an
  existing receiver rule, time/channel criteria, or channel-name resolution.
- A read-only expansion of an existing enabled rule showed its match text and
  technical `searchType`, `offset`, day-of-week and sender/bouquet counts.
  The card did not provide a readable time-range or channel-name summary.
  The existing rule was not changed.

## Consolidated plan C1: manual timer dashboard check (2026-12-03)

- On the actual shared HA dashboard, with explicit approval, one uniquely
  named, disabled, non-recurring five-minute manual test timer was created
  over seven days in the future. The card reported the operation verified;
  its list showed the selected service, requested times and disabled state.
- With separate approval, that specific test timer was deleted through the
  card. The card again reported verification; the test timer was absent and
  the four previously displayed timers retained their displayed names,
  services, times and states. Other properties were not compared.
- This establishes the observed HA workflow only for that one profile; it
  does not establish manual margin configuration or other timer profiles.
  The remaining C1 acceptance cases are still open.

## Consolidated plan C1: recurring manual timer dashboard check (2026-12-04)

- With separate approval, a uniquely named disabled Saturday-only timer was
  created for a future five-minute interval on the selected TV service.
  The HA card displayed the expected time, Saturday recurrence and disabled
  state; its status reported the timer updated and verified.
- A read-only receiver timer-list check found one exact match, disabled with
  `repeated=32` (Saturday). The card did not offer a delete action for this
  recurring timer. After separate cleanup approval, one exact receiver
  delete request returned success. The following receiver list contained
  three timers, no matching test timer, and all three pre-existing timer
  identities. A subsequent HA refresh and full browser reload still showed
  the old four-item coordinator snapshot at that time. The later deployed
  refresh and reconciliation are recorded under C2 below. No further write
  was sent during the stale-snapshot check.
- This confirms only the Saturday mask and this HA/device profile. It does
  not establish other recurrence masks, activation, recurring timer
  management, or all conflict behavior.

## Consolidated plan C2: manual timer interval check (2026-12-04)

- After the refresh fix was deployed to the HA test system, an explicit card
  refresh returned the three pre-existing timers; the stale fourth recurring
  timer was absent, matching the receiver list previously confirmed after
  cleanup.
- Following that reconciliation, the previously approved test timer
  `VU-MANAGER-C2-20261213` was created once on Das Erste HD for
  2026-12-13 12:00–12:05 Europe/Berlin. The HA card reported the timer
  updated and verified, and listed it disabled with the requested interval.
- This confirms the displayed timer interval for this manual timer only.
  Because it is disabled and has not recorded, actual receiver recording
  pre/post margins remain unverified. After separate cleanup approval, the
  card reported the test timer removed and its refreshed list returned the
  three pre-existing timers. No other timer was changed.

## Consolidated plan C3: recordings read-only dashboard check (2026-12-04)

- The real HA card listed 23 recordings and its title sort returned entries
  in ascending title order.
- Selecting an available folder returned a "folder navigation unavailable"
  status and retained the standard-folder data. Folder browsing therefore
  remains unverified. No recording action was taken; the recording preserved
  for earlier media inspection remains untouched.
- After the refresh update, folder navigation was retested read-only:
  selecting "Filme" returned the standard-folder fallback with 23 recordings;
  selecting "Serien" returned no recordings. Both selections reported folder
  navigation unavailable. Title sorting still returned the 23 fallback items
  in ascending order; the card was restored to the standard-folder view with
  20 recordings. No recording was changed or deleted.

## Consolidated plan C1: EPG timer dashboard check (2026-12-03)

- With separate approval, a future five-minute EPG event with no displayed
  timer was used to create one timer through the actual HA card. The card
  reported creation verified and subsequently displayed the event as having
  an active timer. The timer list showed one matching active timer, with
  five minutes before and ten minutes after the displayed event.
- The first separately approved cleanup attempt reported a timer action
  failure, and the card could not load the timer list. The cause was not
  established. A read-only receiver check found the test timer still present
  and active; the HA timer list subsequently loaded and showed it as well.
- After another explicit approval, a second cleanup attempt through the card
  reported success and verification. Both the HA list and a read-only
  receiver check showed the matching test timer absent and four timers
  remaining. Their displayed names, services, times and states matched the
  pre-test display; other properties were not compared.
- These observations apply to this event and receiver configuration only.
  The displayed EPG status does not establish a duplicate-write rejection,
  and other C1 cases remain open.

## Consolidated plan B2: disabled recurring timer edits (2026-12-03)

- With separate approval for creation, rename and cleanup, one uniquely named,
  disabled, future manual test timer was created on a TV service with no
  existing timer. It had a five-minute interval, Monday-only recurrence
  (`repeated=1`), a supplied ASCII description and the observed default
  non-recurrence settings. The receiver confirmed creation.
- A separate `/api/timerchange` request changed only its name and explicitly
  supplied `repeated=1` and the observed description, disabled, recording,
  after-event and disabled VPS values. The receiver confirmed the request;
  all 35 returned fields were compared before and after, with only `name`
  changed and no fields added or removed.
- The uniquely identified test timer was deleted and its absence verified.
  All original timer identities remained present; this identity check does
  not establish that every property of every other timer was unchanged.
  Requests were sent directly to the receiver, not through Home Assistant.
- In a separately approved test, a new timer with the same profile was
  shifted by one minute without renaming it. All 35 fields were compared:
  the old identity was absent, the new interval and derived display and
  preparation times advanced by one minute, and existing log entries were
  retained in order. All other fields remained unchanged. The test timer was
  deleted, its absence verified, and all original timer identities remained
  present. An earlier preflight failed before any write; subsequent read-only
  checks succeeded before the test was started.
- A separately approved enabled Monday-only test timer was created at least
  seven days in the future, renamed and shifted by one minute. After each
  operation all 35 returned fields were compared. Rename changed only the
  name; the shift changed the interval, corresponding display/preparation
  times and append-only logs. Its recurrence and remaining fields were
  preserved. Cleanup and the continued presence of the original timer
  identities were verified.
- A separately approved conflict probe created two disabled test timers on
  the same unused service: one Monday-only recurring and one one-off. Their
  initially separate intervals were changed to overlap by shifting the
  recurring timer. The receiver accepted the change; the one-off timer was
  unchanged and the recurring timer's expected timing and log fields were
  checked against its full object. Both test timers were removed and all
  original timer identities remained present. This shows that the receiver
  did not reject this particular disabled overlap; applications cannot rely
  on its rejection to prevent such a conflict.
- A separately approved disabled Monday-and-Wednesday test timer
  (`repeated=5`) was renamed and shifted by one minute. After each operation
  all 35 returned fields were compared; the recurrence and other
  non-timing properties were preserved. Cleanup and the continued presence
  of the original timer identities were verified.
- A separately approved disabled, non-recurring VPS test timer was created
  with VPS enabled and overwrite enabled, then renamed. The receiver confirmed
  the initial VPS settings; after the rename, all 35 returned fields were
  compared and only the name had changed. The timer was deleted and the
  original timer identities remained present. In another separately approved
  probe, a new timer with the same VPS profile was shifted by one minute;
  all 35 fields were compared, including timing and log changes. Cleanup and
  the presence of original timer identities were verified. Enabled VPS
  timers and other time changes remain unverified.
- The user created and separately approved renaming one isolated, running,
  non-recurring test recording. A fresh read confirmed its running state,
  no-action after-event setting and exact recording association. The receiver
  accepted the rename; only `name` changed across the 35 returned timer
  fields, the same timer remained running, and the associated recording's
  reported file size increased. A separately approved one-minute extension
  was blocked before writing because another enabled timer overlapped the
  proposed extra interval. The user then separately approved shortening the
  end by one minute; all 35 timer fields were compared and the same running
  recording continued to grow. The user subsequently approved stopping this
  test timer. Its absence and the continued presence of the associated
  recording were verified; the recording was intentionally retained for
  inspection. The user deferred that inspection. Size growth is not proof of
  media integrity or playback quality.
  Other running time changes and real-HA editing remain unverified.
- These isolated operations do not establish other recurrence masks, other
  running-timer profiles, other running time changes or media integrity,
  enabled-timer conflicts, concurrency or real dashboard behavior.
  Selected recurring and disabled VPS profiles are now supported for rename
  and a guarded one-minute forward shift, with local simulated tests; the HA
  dashboard-to-receiver workflow and other time changes remain unverified.

## User-reported dashboard acceptance (2026-12-03)

- The user reports successful EPG listing and search, timer creation and
  deletion, and recording deletion. No particular timer profile, recording
  type or receiver trash behavior can be inferred from these reports.
- The user previously reported a manual timer created with configured
  margins behaved correctly. No request/response, interval or margin values
  were captured, so this does not establish manual pre/post-margin semantics.
- The user reports the other requested checks passed, except for the issues
  below. These checks covered automatic bouquet/program loading, timeline
  navigation, dashboard layouts, refresh, displayed timer status, timer
  name/time editing and AutoTimer display. Exact HA version, viewport, timer
  profiles and optional test conditions were not supplied.
- On desktop Safari, text selection and copying fail across the card's views.
  Keyboard focus is visible and controls are operable, but the user reports
  that focus order is sometimes unexpected, including from the EPG additional
  hours selector to the load button. The user wants AutoTimer details to show
  a clearer summary of match text, time range and channel names rather than raw
  criteria. Timer activation/deactivation was unavailable for manual and EPG
  timers, although timer management was enabled. Exact timer eligibility and
  administrator status were not reported.
- These are user-reported outcomes, not independent observations. Accessibility
  with a screen reader and the previously unobserved EPG edge cases remain open.
- Follow-up: the card explicitly requests selectable text, including WebKit's
  prefixed property. A synthetic browser test with a non-selectable parent
  could select card text, but the reported Safari/real-HA cause and fix are
  not independently verified. With the load button enabled, a synthetic
  Chromium check moved focus from the hours selector to that button. Safari's
  keyboard-navigation settings may affect whether Tab stops on buttons;
  that explanation is not confirmed for the user's environment.

## Consolidated plan A: read-only receiver baseline (2026-12-03)

- `/api/about` returned HTTP 200 and identified a Vu+ Uno 4K, VTi 15.0.04,
  OpenVuPlus 3.0 and `OWIF 1.2.8`. Earlier notes record a user-reported
  OpenWebif 1.2.0; the cause of the difference has not been determined.
  These are receiver-reported values, not independently verified packages.
- HTTP requests without credentials succeeded for `/api/about`,
  `/api/timerlist`, `/api/movielist`, `/api/bouquets`, `/api/epgsearch`,
  `/autotimer` and `/autotimer/get`. This establishes access to these reads
  on the tested connection only; it does not prove the authentication policy
  of other endpoints or HTTPS behavior. AutoTimer returned configuration
  format 7 and API 1.3; its package release remains unknown.
- The actual integration client and parsers read a snapshot of four timers
  and 18 recordings, parsed 128 results for a non-sensitive EPG search, and
  parsed four AutoTimer rules. All searched events matched timer status
  `none`; this does not exercise active, disabled or unknown matching on the
  receiver. This is not an HA coordinator, WebSocket or dashboard test.
- Using the actual client and EPG grouping code, four current sequential
  two-hour windows for the first TV bouquet returned 122, 134, 132 and 86
  events. All events belonged to the 29 listed services and overlapped their
  requested window. Across the windows there were 390 distinct event identities
  and 84 repeated observations. No observed event started or ended exactly
  on a window boundary. Adjacent observed events had zero gaps and two
  overlaps; these are observations, not proof of receiver completeness.
  Current status was available for 28 services and incomplete for one;
  next status was candidate for 27, incomplete for one and ambiguous for one.
- Empty windows, exact boundary behavior, unseen gaps and truncation remain
  unverified. No receiver writes were performed. The shared browser page was
  a synthetic card with fixture data, not the actual HA dashboard; see the
  later user-reported dashboard checks above. Independent real-HA and
  screen-reader acceptance remain pending.
- Resource-registration alternatives and their limits are documented in
  [Card resource registration](card-resource-registration.md). The existing
  storage-mode installation flow was subsequently changed as described there;
  YAML resources remain manual.

## Improvements Phase 5: enabled and German-name timer edits (2026-12-03)

- With user approval, isolated enabled and disabled manual timers were each
  shifted by one minute, renamed using `ÄÖÜäöüß`, and shifted again. An
  isolated future EPG timer was renamed as a test, renamed with those letters
  and shifted by one minute. Each step compared receiver fields before and after; intended time
  shifts of derived display/preparation fields and appended log entries were
  checked separately. All three uniquely identified test timers were deleted
  and their absence verified.
- An earlier enabled manual time-shift probe stopped after detecting changes
  in derived time and log fields; the user removed that isolated test timer.
  A subsequent read confirmed its absence. No existing production timer or
  recording was deliberately changed.
- Eligible idle, future, non-repeating default-profile enabled timers may now
  be rescheduled under the existing separate opt-in. Timer names may contain
  printable ASCII and the verified letters `ÄÖÜäöüß`; other non-ASCII
  characters and non-ASCII descriptions remain unavailable. Other receiver
  profiles, other time shifts and the HA dashboard-to-receiver workflow
  remain unverified. These probes are not evidence for running timers.

## Improvements Phase 4: deletion controls (2026-12-03)

- Eligible timer and recording delete controls appear in the row header;
  timer toggle/edit controls and recording descriptions remain in details.
  Confirmation, authorization, opt-in, freshness and identity checks remain
  unchanged. No receiver writes were performed.
- A standalone browser with synthetic Home Assistant responses showed the
  controls without horizontal overflow at widths 320, 375 and 768 pixels
  and in a 420-pixel Sections-like container. Buttons were at least 44 pixels
  high. This is not an actual Home Assistant dashboard or receiver test.
- Real Home Assistant layout and dashboard-to-receiver confirmations/actions
  remain pending; recording deletion requires explicit prior approval.

## Improvements Phase 3: EPG interface (2026-12-03)

- The card defaults to Current Program and loads the first TV bouquet. It
  displays channel rows on a shared, horizontally scrollable timeline with
  current and candidate next-event details. Incomplete and ambiguous results
  are labeled; bounded results do not prove the receiver's guide is complete.
- Event intervals use the Home Assistant time zone. The compact timer control
  retains confirmation, freshness and capability checks; an uncertain result
  blocks that event's control in the card while backend safeguards remain in
  force. No receiver writes were performed for this phase.
- Local regression: 174 Python tests and 56 frontend tests passed, with no
  failures or skips. Python compilation and release metadata validation passed.
- A standalone browser with synthetic Home Assistant responses showed two
  channel rows and internal horizontal scrolling at viewport widths 320, 375,
  768 and 1280 pixels without document overflow. A 420-pixel Sections-like
  container kept the channel column fixed while the timeline scrolled.
  Keyboard focus and right-arrow scrolling were checked; the timer button was
  44 pixels high. This is not a real Home Assistant dashboard or receiver test.
- Actual HA dashboard acceptance, including Sections/mobile layout, screen
  reader behavior and dashboard-to-receiver actions, remains pending.

## Improvements Phase 2: current-program read path (2026-12-03)

The following checks used only read-only requests to the configured receiver.
No timer, recording or receiver setting was changed.

- The first TV bouquet contained 29 services. Four sequential two-hour
  windows at current time and +2, +4 and +6 hours returned HTTP 200, with
  122, 114, 109 and 120 events respectively. Every returned event overlapped
  its requested window and belonged to a listed service. Eighty-two event
  identities appeared in more than one window.
- Of the 29 services, 28 had one observed current event and a later
  candidate; two current events extended beyond the first two-hour window
  and also had a later candidate. One service had no observed current event.
  No service had multiple observed current events. This does not establish
  that any missing event is absent from the receiver's guide.
- Two windows at +24/+26 hours and two spanning local midnight also returned
  HTTP 200; their events overlapped the requested windows and belonged to
  listed services. The midnight observation contained events spanning the
  date boundary, and adjacent windows repeated event identities.
- The implemented OpenWebif client, parser and grouping logic were separately
  run against four current-time windows: 28 service rows had a current event
  and later candidate; one was incomplete. This is not a Home Assistant
  WebSocket or dashboard acceptance test.
- Empty windows, exact boundary events, gaps, ambiguous overlaps, truncation,
  failure behavior and receiver-imposed limits were not all observed on the
  receiver. They remain unverified there; local tests cover representative
  missing, overlapping, invalid and failed responses. In particular, no probe
  proves the receiver returns every scheduled event.

The additive `vuplus_manager/epg/current` WebSocket read path accepts the
same TV bouquet and day/hour offsets as the existing `epg/browse` endpoint.
It validates receiver-provided services and requests up to four sequential
two-hour windows. Window starts do not exceed the existing maximum offset of
six days and 22 hours; the returned `end` is the end of the last requested
window. It rejects invalid, conflicting, out-of-window or unknown-service
events rather than treating them as empty. A request failure fails the whole
read.

The result contains ordered `programs` rows with a service, `current` and
`next` events, and per-event timer status. `current_status` is `available`,
`incomplete` or `ambiguous`; `next_status` is `candidate`, `incomplete` or
`ambiguous`. `coverage` is always `bounded`: even a candidate is the earliest
observed later event, not a proof of complete receiver data. An incomplete
or ambiguous result must not be presented as a definite absence. Timer state
is `unknown` when the coordinator is stale; timer creation remains separately
opted in and administrator-only. The existing browse endpoint and card
behavior remain unchanged until the later UI phase.

## Improvements Phase 1: baseline and probe gates (2026-12-03)

This section defines future evidence collection; it does not report new
receiver probes. No receiver requests, writes, or cleanup were performed for
this baseline.

### Local baseline

- `.venv/bin/python -m pytest -q`: 169 passed, 0 failed, 0 skipped.
- `node --test tests/frontend/*.test.cjs`: 49 passed, 0 failed, 0 skipped.
  The frontend tests intentionally exercise and log simulated error paths.
- Environment: Python 3.13.0, Home Assistant 2025.4.4,
  `pytest-homeassistant-custom-component` 0.13.236, pytest 8.3.5 and
  Node 24.22.1. The tests use local stubs; they do not establish behavior on
  the target receiver or the actual HA dashboard.

### Current implementation contract

| Area | Current behavior and limitation |
|---|---|
| EPG mode | The card defaults to search. Bouquet discovery selects the first TV bouquet, but the program view requires a separate load action. |
| EPG window | TV `epg/browse` validates the bouquet and its services, requests `/api/epgmulti` with `bRef`, Unix `time` and `endTime=120`, and returns events overlapping a two-hour window. A missing event in that window does not prove that no next event exists. |
| EPG data | The parser requires `id`, `sref`, `title`, `begin_timestamp` and positive `duration_sec`; `sname`, `shortdesc` and `longdesc` are optional text. It derives `end_timestamp`. The browse result also supplies the service list, window bounds, timer freshness and timer-create availability. |
| EPG actions | Matching produces `active`, `disabled`, `none` or `unknown`; stale timer data is unknown. Creation remains administrator-only and opt-in. |
| Timer identity | Internal edit identity is `sref`, `begin`, `end`, `name`, `disabled`, `description` and `eit`; uniqueness uses service and original begin/end. The frontend receives display metadata and opaque tokens, not raw mutation identifiers. |
| Timer toggling | The local implementation supports eligible future, idle, non-repeating manual and EPG-associated timers. EPG toggle behavior on the receiver and the HA-to-receiver workflow remain unaccepted. |
| Timer edits | Rename and exactly one-minute forward shifts are locally implemented for the observed default profiles, recurring masks `1` and `5` in the supported states, and the disabled VPS+overwrite profile. Only future, idle timers with the complete observed 35-field profile qualify. Arbitrary time changes, running timers, disabled EPG timers and other unverified profiles are unavailable. HA-to-receiver edit workflows remain pending D6. |
| Deletion | Timer and recording deletion both have confirmation dialogs and server-side checks. Stop-and-delete has a distinct warning and additional guards. |

### Local C4 regression evidence (2026-12-04)

- `.venv/bin/python -m pytest -q tests/test_timer_create.py tests/test_epg_timers.py`:
  180 passed, 0 failed.
- `node --test tests/frontend/*.test.cjs`: 75 passed, 0 failed, 0 skipped.
- These are local automated tests with simulated receiver responses. They do
  not establish target-device behavior or Home Assistant-to-receiver
  acceptance; see the profile matrix and D6–D7.

The edit guard also checks `state`, `repeated`, `justplay`, `cancelled`,
`tags`, `dirname`, `afterevent`, `vpsplugin_enabled`,
`vpsplugin_overwrite`, `vpsplugin_time`, `autoadjust`, `always_zap`,
`dontsave`, `allow_duplicate`, `asrefs` and the presence/value of `filename`.
`timerchange` currently sends `sRef`, `begin`, `end`, `channelOld`,
`beginOld`, `endOld`, `name`, `description`, `disabled`, `justplay`,
`afterevent`, `repeated`, `vpsplugin_enabled`, `vpsplugin_overwrite` and
`vpsplugin_time`. This is the current guarded request, not proof that the
listed fields exhaust the receiver's schema or preserve non-default values.

### Read-only EPG evidence matrix

All rows below are **pending** unless a separate result is recorded. Prior
two-hour window evidence elsewhere in this document does not establish
current-and-next completeness.

| Scenario | Evidence required |
|---|---|
| Normal current and next | For a receiver-listed TV bouquet and service, record whether one window contains an event overlapping the selected instant and its chronological successor. |
| Long current event | Observe a current event ending beyond the initial two-hour window; compare bounded follow-up windows and determine whether the successor can be identified. |
| Gap or no data | Distinguish a known gap, an empty response and an incomplete horizon; do not conclude that no successor exists from an empty window. |
| Window boundaries and midnight | Check events beginning or ending exactly at the window boundary and crossing local midnight; compare Unix instants and configured time zone rather than formatted strings. |
| Ordering and duplicates | Check event order, repeated identities across adjacent windows, overlaps and membership in the receiver-provided service list. |
| Limits and failures | Record HTTP status, response shape, supported parameters, latency and any receiver truncation or error. Establish whether the observed result can indicate completeness. |
| Future navigation | Check an existing supported future offset separately from the current view and ensure the old two-hour browse contract remains usable. |

For initial exploration, use at most four sequential two-hour windows per
scenario, starting with the selected instant and advancing by two hours;
stop on an error, unexpected response or device impact. Do not query past the
existing seven-day navigation range. This is a conservative **probe limit**, not
a chosen production horizon or proof of a receiver limit. If the next event
lies beyond the tested horizon, mark the result incomplete. Probe an
alternative endpoint only after its read-only semantics and a similarly
bounded request plan are established. Record the request count, offsets,
status, shape, completeness and sanitized observations, not the private
bouquet, service or program values.

### Isolated timer-edit evidence matrix

This is the current summary of the isolated device probes recorded in the
historical sections above. The three status columns are independent:
`Implemented locally` describes guarded code and local tests; `Device probe`
describes only the listed receiver operation/profile; `HA acceptance` means
the complete dashboard-to-receiver workflow and remains separate. These
isolated probes are not HA acceptance.

| Timer profile | Device probe | Implemented locally | HA acceptance |
|---|---|---|---|
| Future idle manual, disabled, default profile | Rename and one-minute shifts observed; tested German letters and full returned-field comparisons | Rename and exactly +60 seconds | Pending D6 |
| Future idle manual, enabled, default profile | Rename and one-minute shifts observed; tested German letters and full returned-field comparisons | Rename and exactly +60 seconds | Pending D6 |
| Future idle EPG-associated, enabled, default profile | Rename and one-minute shift observed; tested German letters and full returned-field comparisons | Rename and exactly +60 seconds | Pending D6; EPG edit workflow not accepted |
| Future idle EPG-associated, disabled, default profile | Unverified | Unavailable pending profile evidence | Not offered |
| Future idle manual, Monday-only mask `1`, enabled or disabled | Rename and one-minute shift observed; all 35 fields compared | Rename and exactly +60 seconds | Pending D6 |
| Future idle manual, Monday-and-Wednesday mask `5`, disabled | Rename and one-minute shift observed; all 35 fields compared | Rename and exactly +60 seconds | Pending D6 |
| Other recurrence masks or states | Unverified | Unavailable | Not offered |
| Running recording timer | Rename and one-minute end shift observed; media integrity remains unverified | Blocked; running timers are not editable | Not accepted; integrity evidence required |
| Future idle manual, disabled VPS and overwrite enabled | Rename and one-minute shift observed with all 35 fields compared | Rename and exactly +60 seconds for this profile only | Pending D6 |
| Other VPS states or enabled VPS timers | Preservation unverified; an earlier omitted-parameter rename changed VPS state | Unavailable | Not offered |
| Non-default metadata/properties or unsupported names/descriptions | Unverified per property and combination | Unavailable until separately verified | Not offered |
| Missing, unknown or newly observed fields | Blocked pending safe representation and preservation evidence | Blocked; exact observed profile required | Not offered |

For each probe, select a new uniquely named disposable timer and
receiver-provided service, with a bounded non-conflicting interval. Before
writing, read the timer list, reject ambiguous identities, same-service
overlaps or unknown recurring conflicts, and identify the test using service,
original begin/end and the unique test name. Never modify production timers or
recordings. Take a fresh read immediately before the mutation and stop if any
relevant field or identity changed.

Compare the **complete receiver response object**, including field presence
and types, before and after the single intended change. At minimum compare
all identity, guard and request fields listed above, `serviceref`,
`servicename`, and any additional receiver-reported fields. Check the intended
new name or times separately; for rescheduling also verify the old identity is
absent and the new identity uniquely present. Examine expected state changes
explicitly rather than ignoring them. Repeat with representative conflict,
local-time/DST, timeout and post-write mismatch cases in local tests; perform
device-side failure probes only if they can be bounded safely. A positive
response alone is not a pass. If any field is missing, unrepresentable or
unexpectedly changed, or a read/write outcome is uncertain, stop, mark that
profile unverified and inspect the receiver before any further operation.
Never blindly retry.

Current repository guidance permits read-only API calls and creating or
editing timers without an additional request. All other receiver writes,
including **deleting a test timer or recording**, require explicit prior user
permission. Obtain approval before any test that could start or stop a
recording, change other receiver settings, or require other side effects;
do not assume permission to create or edit includes permission to clean up.
Before cleanup, re-read and uniquely identify only the disposable object,
confirm the appropriate approval, delete it once, and verify its absence.
If identity or outcome is uncertain, do not automatically delete or retry;
report the situation to the user. Record approval, outcome and cleanup status
without credentials, tokens, private addresses, paths, service references,
program details or unsanitized receiver responses.

No broader editing capability may be exposed until the corresponding
profile-specific request semantics, full field preservation, identity,
conflict behavior and post-write reconciliation are verified. Local tests and
real HA-to-receiver acceptance remain separate gates.

## Phase 6 delivery status (2026-12-01)

- Saved searches and their storage decision are deferred to Phase 7 by user
  request; no storage change or new automatic timer behavior was introduced.
- Local regression checks pass: 155 Python and 40 frontend tests, exit 0 with
  no failures or skips. These run with HA 2025.4.4 and local receiver stubs,
  not the target HA 2026.11.3 instance.
- User-supplied desktop screenshots show the tabbed card, connected status
  and timer list in a Sections dashboard. They establish visible rendering,
  not successful action payloads, full-width acceptance or mobile behavior.
- Still required: fresh HACS installation, repeat update of the current
  package, official HACS validation, target-HA desktop/mobile browser flows
  and dashboard-to-receiver action acceptance with isolated approved data.
  Prior scoped receiver probes retain their existing evidence status.
- No new receiver write, deletion, HACS operation or target-HA configuration
  change was performed for this phase. Release-wide signoff remains open.

## Known environment

- User-reported receiver: Vu+ Uno 4K.
- User-reported image: VTi 15.0.04 / OpenVuPlus 3.0.
- User-reported OpenWebif: 1.2.0.
- User-reported Home Assistant test-instance version: 2026.11.3.
- AutoTimer is reported to be installed; its version and API are unverified.
- On 2026-11-30, the user reported that the integration runs on a Home
  Assistant test instance, its log contains no errors, and updates through
  the configured HACS custom repository succeed. The user subsequently
  reported the successful read-only checks listed below. Local receiver
  responses were supplied, but are not published as fixtures because they may
  contain private information. This is user-reported operational evidence, not
  independent receiver acceptance.

## Read-only checks

With explicit permission and access to the target receiver, record the actual
receiver model, image, OpenWebif version, Home Assistant version, and the
results of connection, timer-list, recording-list, and EPG-search checks.
Do not record credentials, tokens, private addresses, or private program data.

| Check | Result |
|---|---|
| Receiver connection | User reports success; transport and authentication not independently verified |
| Default recording list | User-supplied response parsed successfully; HTTP status and authentication not recorded |
| EPG search | User-supplied response parsed successfully; HTTP status and authentication not recorded |
| Timer-list response | User supplied an empty list and a post-create list with one test timer |
| Timer-list dashboard view | Automated tests only; actual Home Assistant display not verified |
| TV bouquet, services and time-window EPG | User reports HTTP 200; supplied JSON has matching EPG events for current, +24-hour and +48-hour two-hour windows. For +48 hours, the user also reports the Bruno overlap assertion passed |
| Extended TV EPG windows | Read-only receiver requests for +6, +72 and +166 elapsed hours returned HTTP 200; all returned events overlapped their requested two-hour windows (81, 106 and 43 events respectively). The extended Home Assistant card flow remains unverified |
| Radio bouquet and EPG | User reports HTTP 200; supplied service list is populated but the EPG is empty, so populated radio event behavior is not verified |
| New bouquet navigation card | Simulated-browser and automated checks only; not verified on the Home Assistant test instance |
| EPG timer matching | The supplied test timer matches the selected event by service and event ID |
| Status display | User reports success |
| Desktop dashboard card | User reports success |
| Mobile dashboard card | Not verified on the test instance |
| AutoTimer version and API | Not verified |

## User-reported usability issues

- The user reports that EPG result titles in the dashboard card cannot be
  selected in Safari on desktop. This has not yet been independently
  reproduced or diagnosed.
- Manual registration of the dashboard JavaScript resource is cumbersome.
  Investigate supported Home Assistant resource-registration options before
  changing the installation flow; automatic registration is not yet verified.

## Write and deletion checks

On 2026-11-30, the user approved personally creating and removing one isolated
test timer. The user reports that the timer was created, checked and removed,
and that configured pre- and post-recording margins were applied. The actual
request endpoint and response were not reported; conflict behavior has not
been verified. This is not authorization for the assistant to access or
change the receiver, and no receiver mutation was performed by the assistant.
At that stage, general timer editing, recording stop/deletion, and AutoTimer
rule management remained unavailable. EPG creation and eligible non-repeating timer actions
are implemented behind explicit per-receiver opt-ins; their Home Assistant
integration paths have not yet been tested on the device. Additional device
writes require explicit authorization and isolated test data.

The user personally ran an isolated Bruno test of
`GET /api/timeraddbyeventid` with `sRef` and `eventid`, followed by cleanup
via `/api/timerdelete`. Both responses were reported as HTTP 200 with
`result: true`. The supplied post-create timer list contains one matching
timer covering the event, with five minutes before and ten minutes after it;
the user confirmed the timer was absent from the final list. Conflict and
error behavior remain unverified. This is user-reported evidence, not an
independently executed device test.

Do not alter existing production timers or recordings. After approval, record
the operation, result, cleanup, and receiver behavior without sensitive data.
The integration's opt-in timer creation path and dashboard still require a
separately approved, isolated end-to-end test on Home Assistant and the
receiver; Phase 2 device acceptance remains open.

The user has separately approved personally testing isolated manual creation,
editing, toggling and a disabled recurring timer. Candidate Bruno requests
have been prepared. The user reports HTTP 200 for manual creation and supplied
a response with `result: true`. A refreshed timer list confirms the matching
identity, interval and disabled state. The user also reports HTTP 200 and
supplied `result: true` for a name edit. A refreshed list shows the new name,
unchanged service and interval, and disabled state. The user reports HTTP 200
for both toggles; responses report success, and refreshed lists show the test
timer enabled and then disabled again. The user reports HTTP 200 and supplied
`result: true` for deletion; a refreshed list confirms cleanup. For a separate
recurring timer, the user reports HTTP 200 and supplied `result: true`; a
refreshed list confirms the matching identity, `repeated: 1` and disabled
state. The user reports HTTP 200 for its deletion and supplied a successful
response; the refreshed list confirms cleanup. Weekday semantics remain
unconfirmed for other values. In a separate scripted test, the user confirmed
that `repeated: 1` was displayed as Monday only. HTTP 200, disabled state and
cleanup were recorded; the script did not delete the timer. A separate
user-created, disabled Tuesday-only timer returned `repeated: 2`; the user
deleted it and the refreshed timer list confirms cleanup. The user reports
creating a timer for Wednesday and Saturday; its supplied timer list shows
`repeated: 36` and disabled state. The user chose to keep this timer. This is
consistent with a bitmask but does not independently establish other values.
The user later selected all seven days for the same timer; a new list shows
`repeated: 127` and the timer still disabled.

The integration now implements opt-in manual creation and toggle, plus
deletion of eligible manual and EPG-associated timers, with administrator
checks. The user-executed Bruno probes do not validate the Home Assistant
workflow; test it separately with an explicitly approved, isolated timer and
verify cleanup before production use.

The local implementation also offers guarded toggling for eligible
EPG-associated one-time timers. No receiver-side EPG toggle has been tested or
reported; this profile remains unaccepted until a separately approved isolated
Home Assistant-to-receiver test is completed. Recurring and other unsupported
profiles remain unavailable.

The manual form also supports creating disabled repeating timers with selected
weekdays. Automated tests cover weekday masks, conflicting timers and
uncertain results. The user's isolated receiver test established a Monday
creation, but the new Home Assistant recurring-creation workflow has not
been tested on the receiver. Home Assistant and receiver time zones must
match; verify the created timer before enabling it.

In an additional user-approved isolated name-edit probe, the saved before and
after timer lists show the same identity and disabled state, but the
description was cleared and VPS overwrite changed from true to false. HTTP
status was 200 as reported by the user. The user deleted the test timer and
the supplied timer list confirms cleanup. General editing remains disabled;
this probe does not establish safe preservation of timer properties.

In a subsequent separately approved isolated name edit, the request explicitly
sent the test description and disabled VPS values. The user reports HTTP 200
and `result: true`; comparison of the saved timer lists shows only the name
changed, and the final list confirms cleanup. This covers one timer state, not
preservation of enabled VPS overwrite or arbitrary non-default properties.
General timer editing remains unavailable.

The integration now offers a separately opted-in rename for the matching
idle, non-repeating default profile. Its automated tests cover property
preservation and uncertain outcomes, but the actual Home Assistant-to-receiver
rename workflow has not been tested; it needs separate authorization and an
isolated timer before production use.

The user ran the isolated active-timer probe and reported that creation,
renaming, property comparison and deletion were verified. This covers one
enabled, not-yet-running non-repeating timer with the tested default profile;
it does not establish safety for running, recurring or non-default timers.

For a separately approved time-change probe, the user reports HTTP 200 and
`result: true`. Saved before and after lists show a disabled, non-repeating
test timer's start and end each shifted by 60 seconds; its description and VPS
fields were unchanged. The name also changed: the user confirmed entering a
different name in the request. The user reports deleting this test timer and
an empty timer list; no cleanup response was saved. This single probe is not
evidence of safe general editing.

The integration now offers a separately opted-in time change for eligible
disabled, non-repeating default-profile timers with minute-aligned timestamps.
This implementation has automated tests, but its Home Assistant-to-receiver
workflow and time changes other than the observed one-minute shift have not
been verified on the device.

The user supplied read-only JSON responses on 2026-11-30. These were checked
locally without reproducing personal data in this document. The initial timer
list contained no timers; a later user-supplied response contained the test
timer. Raw responses may contain private information and must not be committed.

## Phase 4 evidence (2026-12-01)

- Read-only `/api/getlocations` returned two configured recording roots.
  `/api/movielist?dirname=...` returned the requested directory, recording
  metadata and bookmarks for both. The implemented integration client and
  parser accepted both lists (23 and 0 recordings; 3 and 5 bookmarks).
  Full paths and program metadata are not recorded here.
- `/autotimer` returned four existing rules using configuration format 7.
  `/autotimer/get` reported API version 1.3 and a version value of 7; this
  is not an independently established plugin package/release version.
- The user explicitly approved creating, editing and deleting isolated
  disabled test rules, without activation or triggering a rule scan.
  Two uniquely named test rules were created disabled, had name/match text
  changed, and were removed. Refreshed lists verified cleanup; the first
  before/after comparison also confirmed all pre-existing rules unchanged.
  Structural attribute and child-element comparison verified the narrow edit.
- The implementation exposes only supported name/match edits on disabled
  rules without additional unsupported settings. Disabled rules can also be
  deleted. New rules inherit receiver defaults and remain disabled.
  Active rules are read-only; activation and explicit scans are unavailable.
- Local HTTP-stub and authenticated HA WebSocket tests cover folder tokens,
  bookmarks, filters, pagination, authorization, opt-in, stale rules,
  unsupported APIs, XML entity rejection and uncertain mutation outcomes.
- Integrated-browser checks used the actual packaged modules with simulated
  Home Assistant replies. At 375 and 1280 pixels there was no horizontal
  overflow. Folder/filter/sort requests and confirmed disabled-rule editing
  were exercised; receiver-supplied HTML-like titles remained plain text.
  This does not constitute a real HA-to-receiver dashboard acceptance.

Duplicate and conflict policies remain receiver/plugin responsibilities.
The integration neither triggers parsing nor guarantees that independently
configured automatic rules cannot overlap manual or other automatic timers.

## Phase 5 evidence (2026-12-01)

- The user explicitly approved creating two short, uniquely named disposable
  recordings, deleting the completed one, and stopping/deleting the running
  non-repeating one. No existing recording was selected for mutation.
- Preflight: default movie list contained 17 recordings and the timer list was
  empty. Both new enabled one-time timers had bounded end times and no
  receiver power action. TV services were obtained from the receiver.
- Both running test timers returned a filename stem exactly equal to the
  movie filename without `.ts`; the movie service reference embedded that
  exact full media filename. Titles were not used as the stop association.
- The first bounded test ended naturally. An initial strict check expected a
  finished timer entry and stopped when it was unavailable; the subsequent
  fresh timer list was empty. No replacement test was created. Only the
  previously identified completed test was then deleted.
- `GET /api/moviedelete` with the receiver-supplied `sRef`, without `force`,
  returned explicit `result: true` for both tests; refreshed movie lists
  confirmed absence. The completed test's observed `.ts`, `.eit`, `.ts.meta`,
  `.ts.cuts`, `.ts.ap`, and `.ts.sc` files were removed from the source
  directory. The stopped test had the same observed files except `.ts.ap`;
  all were removed.
- For the running test, a fresh check confirmed state 2, `repeated: 0`,
  `justplay: 0` and the same exact filename. `GET /api/timerdelete` with
  `sRef`, `begin`, and `end` returned explicit success. A fresh timer list
  confirmed absence before the recording was deleted. No recurring timer
  was created, stopped, deleted or modified.
- Read-only `/file?dir=...` inventories verified source-file removal. Explicit
  checks of `.Trash` and `movie_trash` under the recording directory and its
  parent found no test files; the parent's `movie_trash` existed. No trash
  recovery or forced deletion was attempted. This demonstrates the observed
  deletion behavior, not all image configurations or physical data erasure.
- Final default movie reference set exactly matched the original 17 entries;
  zero timers remained. Both disposable tests were cleaned up.
- Implementation adds independent default-off completed-delete and
  stop/delete options, opaque recording identities, fresh checks, a shared
  timer-write lock, recurrence/ambiguity protection, explicit partial errors
  and a recording-write uncertainty guard. Recurrence protection and failure
  paths are tested locally, not by stopping a recurring device timer.
- Authenticated HA tests with local HTTP receiver stubs cover both actions,
  permissions, opt-in, confirmation, selected folders, stale/changed/duplicate
  identities, retained files despite a success response, stop timeouts,
  unverified stops and retry blocking. Packaged-browser checks with simulated
  HA replies exercised cancellation, both actions and German partial-failure
  feedback at 375/1280 pixels without horizontal overflow.

Actual HA-to-receiver dashboard writes, other media formats, split recordings,
other trash settings and independent recovery remain unverified. Unknown
active timer filenames suppress recording actions rather than assuming that a
recording is completed. All destructive actions remain administrator opt-in.

## Interface refinement evidence (2026-12-01)

The four-tab layout, EPG subviews, manual timer dialog and expandable list
actions were checked with actual packaged modules against synthetic Home
Assistant replies. Browser checks covered 320/375/768/1280-pixel viewports,
a narrow card inside a desktop viewport, keyboard navigation, dialog focus,
draft retention, cancellation, validation failure/success and read-only/stale
controls. No receiver write was performed for this work. The updated layout
still requires acceptance in the actual Home Assistant desktop/mobile dashboard
after a Home Assistant restart and browser refresh.
