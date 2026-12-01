# Receiver Acceptance

Status: **Not completed overall**. Individual approved receiver probes are
recorded below; actual Home Assistant dashboard-to-receiver acceptance remains
open. Later phase sections supersede earlier historical availability statements.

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
