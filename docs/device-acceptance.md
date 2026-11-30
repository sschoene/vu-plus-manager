# Receiver Acceptance

Status: **Not completed**. This document records outstanding device validation;
it is not evidence that the operations below work on the target receiver.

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
| TV bouquet, services and time-window EPG | User reports HTTP 200; supplied JSON has valid services and matching EPG events for current and +24-hour two-hour windows |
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
Timer editing and deletion, recording stop/deletion, and AutoTimer rule
management remain unavailable. EPG timer creation is implemented behind
an explicit per-receiver opt-in; its integration path has not yet been
tested on the device. Additional device writes require explicit authorization
and isolated test data.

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
unconfirmed.

The integration now implements opt-in manual creation, toggle and deletion
with administrator checks. The user-executed Bruno probes do not validate the
Home Assistant workflow; test it separately with an explicitly approved,
isolated timer and verify cleanup before production use.

The user supplied read-only JSON responses on 2026-11-30. These were checked
locally without reproducing personal data in this document. The initial timer
list contained no timers; a later user-supplied response contained the test
timer. Raw responses may contain private information and must not be committed.
