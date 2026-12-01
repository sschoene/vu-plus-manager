# Bruno receiver checks

These collections prepare OpenWebif contract checks. They do not themselves
enable integration capabilities. Receiver-specific behavior must be verified
separately.

## Safety

- `read-only/` and `timer-write/` are **separate collections**. Open the
  read-only collection first.
- The timer requests **modify receiver state even though they use GET**.
  Never run the whole write collection or use the collection runner for it.
  Send each write request individually, only for an explicitly approved,
  isolated test timer, after checking its identity.
- The write scripts request a separate confirmation and call Bruno's
  runner-only `skipRequest()` as an additional safeguard. Do not rely on
  scripts as the sole protection: their behavior depends on your Bruno
  version and has not been validated on your installation.
- Never change existing production timers or recordings. If a timeout,
  unexpected result, or ambiguous state occurs, read the timer list and
  resolve the state before doing anything else. Never blindly retry a write.
- Responses and request URLs may contain private information. Do not share
  raw request URLs, headers, credentials, addresses, paths, or program data.

## Setup

1. In Bruno choose **Open Collection** and open `bruno/read-only/`. Open
   `bruno/timer-write/` separately only when you are ready for a write test.
2. Select the `Local` environment in each collection. Set the secret
   `receiver_url` locally in Bruno to the receiver's full base URL, including
   scheme and port when needed, without a trailing slash or path. It is
   intentionally unset in the files. Do not commit the value.
3. If OpenWebif requires Basic authentication, create `receiver_username`
   and `receiver_password` as secret variables in each collection's `Local`
   environment. In each request set **Auth → Basic**, referencing
   `{{receiver_username}}` and `{{receiver_password}}`. If authentication is
   disabled, leave the default **None**. Use trusted HTTPS when available;
   Basic authentication over HTTP is unencrypted.
4. In the read-only collection set `search_term` to a search term that
   returns a suitable future EPG event. This regular variable is stored in
   the environment file; avoid sensitive terms or mark it secret in Bruno.

Bruno stores secret variable values locally rather than in the collection
files. Never paste secrets into the request files or share them in reports.

## Read-only checks

Send requests individually: receiver information, EPG search, timer list and
recording list. Each includes basic HTTP and response-shape tests. Empty lists
are valid. For the write test, choose a future event and verify it does not
already have a matching timer; keep the event's service reference and event
ID locally. Review existing timers and arrange a way to identify and remove
only the new test timer before proceeding.

### Phase 3 EPG navigation checks

The requests numbered 05–14 are read-only candidates based on the
[OpenWebif API documentation](https://github.com/E2OpenPlugins/e2openplugin-OpenWebif/wiki/OpenWebif-API-documentation).
Run **TV bouquets**, **Radio bouquets**, **TV services** and **Radio services**
first. For **Service EPG**, select a service reference from the services
response and enter it as the request's `browse_service_ref` variable. For
**Bouquet EPG window**, select a bouquet reference from the bouquet response
and enter it as the request's `browse_bouquet_ref` variable. The latter asks
for events starting at the current Unix time with `endTime=120`; the exact
window and boundary semantics still need to be verified on the receiver.

Record each HTTP status, Bruno test result, response structure and whether
the reported service and time window match the request. Empty lists alone do
not verify populated event fields. Request variables are stored in the
request files: remove service and bouquet references before committing. Raw
responses can contain private program and receiver data; sanitize them before
sharing or storing. These checks do not change channels or create timers.
**Bouquet services** queries the selected bouquet directly; **Future bouquet
EPG** uses the same two-hour window beginning 24 hours from the request time.
Requests 13 and 14 repeat the bouquet-service and current EPG checks for
radio.

Request **15 - EPG window in 48 hours** is an additional read-only probe.
Set its `browse_bouquet_ref` request variable to the same TV bouquet used
in request 12. It requests a two-hour window beginning exactly 48 elapsed
hours after execution, not necessarily the same local time across DST.
An empty event array is valid but does not verify populated window behavior.
The overlap assertion checks time bounds; matching service references to the
selected bouquet still requires comparison with request 11. The user reported
HTTP 200 and a passed overlap assertion for a populated response; its event
services matched request 11. Remove the reference before committing.

## Isolated timer check

1. Obtain fresh approval for this specific test. Choose an event far enough
   in the future to allow immediate cleanup. In the create request's **Vars**
   tab, set `test_service_ref` and `test_event_id` using the EPG response,
   and set `confirm_create` to `CREATE_ONE_TEST_TIMER` for that single
   approved request. Request variables are stored in the request file:
   remove these values before committing. Do not reuse a production timer.
2. Send **Create isolated EPG test timer** once. Observe the HTTP status,
   `result` and sanitized `message`. Clear `confirm_create` in whichever
   scope it was set immediately.
   A failed assertion is not a successful create. On a timeout or uncertainty,
   check the timer list; do not retry.
3. Send **Timer list** from the read-only collection. Identify the new timer
   and check its service, event, times, state, and receiver margins. If its
   identity is uncertain, stop; do not delete anything.
4. To clean up manually through Bruno, set the delete request's pre-request
   variables `test_timer_begin` and
   `test_timer_end` to the exact Unix timestamps from the newly created timer,
   and verify `test_service_ref` matches that same timer. Set
   `confirm_delete` to `DELETE_ONLY_TEST_TIMER` in the same request.
   Send **Delete isolated test timer** once and immediately clear
   `confirm_delete`. Alternatively, remove only that timer in OpenWebif.
   Remove request-variable values from the file before committing it.
5. Read the timer list again and confirm that the test timer is gone and
   existing timers remain unchanged. Clear the test variables.

The create and delete endpoints, query parameters, JSON result and receiver
semantics are candidates, not compatibility guarantees. The tests verify
the reported response, not the actual resulting state; the separate timer-list
checks are essential.

## Phase 3 isolated manual and recurring timer checks

The user approved personally testing manual create, edit, toggle and
recurring create with isolated test timers and cleanup. The requests in
`timer-write/` numbered 03–07 are candidate contracts from the general OpenWebif
documentation, not verified integration features. Never run this collection
as a batch. Confirmations for requests 03–07 are empty by default. Requests may
contain a prefilled test service, interval and name; review them against
the current timer list. Enter or update identifiers in each request's
**Vars → Request** tab, not in the environment. Reload the collection after
editing request files outside Bruno. Clear confirmations immediately
after sending. Scripts cannot verify which timer the receiver will alter;
you must match every reference and timestamp against the current timer list.

1. Read the timer list. Choose a service and a unique name beginning with
   `VU-MANAGER-TEST-` followed by up to 32 letters, digits or hyphens. Choose
   a five-minute interval at least seven days in the future, avoiding
   existing timers. Convert its start and end to Unix seconds. Confirm a
   cleanup path in OpenWebif before sending any request.
2. Open **03 - Create manual timer**. Set or check `test_service_ref`,
   `test_begin`, `test_end` and `test_name`; set only `confirm` to
   `CREATE_MANUAL_TEST`. Send it
   once. The request asks the receiver to create it disabled. Immediately
   clear `confirm`, read the timer list, and verify its name, exact
   receiver-returned identity, interval and disabled state. If not disabled,
   stop and clean up this timer through OpenWebif.
3. If identity and state are certain, copy the receiver-returned identity
   and original name into **Edit manual timer**. Set `confirm` to
   `EDIT_MANUAL_TEST`; send once and clear the confirmation. The request
   appends `-EDITED` to the name and requests a disabled timer. Read the
   timer list again and verify the edited name, identity and disabled state.
4. Copy the current identity and edited name into **Toggle manual timer**.
   Set `confirm` to `TOGGLE_MANUAL_TEST`; send once, clear it, and verify the
   test timer became enabled. Only if the state is certain, repeat that
   deliberate confirmation once to disable it, clear it, and verify the
   disabled state again. This endpoint toggles rather than sets state: never
   retry it after an uncertain result.
5. To clean up, copy the exact current receiver-returned identity and edited
   name into **Delete test timer**, set `confirm` to `DELETE_PHASE3_TEST`,
   send once, clear the confirmation and verify the test timer is absent.
   Alternatively, delete only this identified timer in OpenWebif.
6. Only after the first timer is removed, repeat steps 1 and 2 with a
   **different** unique name and **Create recurring timer**; its confirmation
   is `CREATE_RECURRING_TEST`. It requests `disabled=1` and `repeated=1`.
   Check the returned repeat and disabled fields without assuming which
   weekdays `1` means. Do not enable this recurring timer. Delete only that
   uniquely identified test timer as in step 5 and verify it is absent.

The guards allow creation, edit and toggle only for short intervals at least
24 hours ahead; the delete guard also permits closer future intervals.
Receiver margins or transformations can change the returned times: use the
actual returned identity and stop if it does not meet the guard. If the
request is blocked, the timer is too close, or identification is uncertain,
do not bypass the guard; resolve it in OpenWebif. Record HTTP status,
`result`, the sanitized outcome, state before/after each operation and
cleanup confirmation. Never include credentials, addresses, paths or private
program information in shared evidence.

### Isolated property-preservation probe

Request **08 - Edit timer with preserved properties** is a candidate for a
separately approved test, not a verified general edit contract. Create a new
disabled test timer and read its receiver-returned state before sending it.
Use it only if the timer is unique and has the expected description
`VU-MANAGER-DESCRIPTION-TEST`, `disabled=1`, `justplay=0`, `afterevent=3`,
`repeated=0`, `vpsplugin_enabled=false`, `vpsplugin_overwrite=false`,
`vpsplugin_time=-1`, no tags and default recording location. Stop if any
property differs. This does not verify preservation of an enabled VPS
overwrite setting; the endpoint may also change other untested properties.

Copy the exact receiver-returned service and times, and the test name, into
the request variables. Confirm with `EDIT_PRESERVATION_TEST`, send once,
immediately clear the confirmation, and read the timer list. Compare the
before and after states, then remove only the identified test timer in
OpenWebif and verify cleanup. On failure or timeout, read the timer list and
do not retry blindly. Remove private request-variable values before committing.

### Isolated VPS preservation probe

Request **09 - Edit timer with VPS enabled** is a candidate for the separately
approved VPS test. It sends `vpsplugin_enabled=1` and `vpsplugin_overwrite=1`.
Create a separate short, disabled, non-repeating test timer in OpenWebif at
least 24 hours ahead; do not use an existing timer that you intend to keep.
Before proceeding, check its receiver timer list: its unique name must start
with `VU-MANAGER-TEST-`; its description must be
`VU-MANAGER-DESCRIPTION-TEST`; and it must have `disabled=1`, `justplay=0`,
`afterevent=3`, `repeated=0`, `vpsplugin_enabled=true`,
`vpsplugin_overwrite=true`, `vpsplugin_time=-1`, no tags and the default
recording location. Stop if any field differs, VPS cannot be enabled, or the
timer cannot be uniquely identified. The guard checks the entered identity,
not the receiver's current state.

Enter the exact service reference, begin and end timestamps from the receiver
list, and the original test name into request 09's variables. Set `confirm`
to `EDIT_VPS_PRESERVATION_TEST`, send the request once and immediately clear
the confirmation. Record the HTTP status and `result`, then read the timer
list again. Compare all relevant before/after fields, including both VPS
flags and the description; only the name is expected to change. If a timeout
or unexpected result occurs, inspect the timer list and do not retry blindly.
Remove only the separately created test timer in OpenWebif and confirm it is
absent from a fresh list. Remove request-variable values before committing.

### Isolated timer time-change probe

Request **10 - Edit isolated timer time** is a candidate for the separately
approved time-change test. It moves both start and end one minute later while
retaining the test name. Read the timer list immediately before the request
and uniquely identify the separately created, disabled, non-repeating test
timer. Verify its description is `VU-MANAGER-DESCRIPTION-TEST`, `justplay=0`,
`afterevent=3`, `vpsplugin_enabled=false`, `vpsplugin_overwrite=false`,
`vpsplugin_time=-1`, no tags and default location. Its interval must be no
longer than 30 minutes and start at least 24 hours ahead. Check that the
one-minute shift does not overlap another timer; stop if any check fails.
The guard cannot independently verify the receiver state or conflicts.

Enter the exact receiver-returned service, original begin/end timestamps and
original name into request 10. Set `confirm` to `EDIT_TIMER_TIME_TEST`, send
once and immediately clear the confirmation. Read a fresh timer list and
compare the old and new identity, disabled state, description, recurrence,
VPS fields and other settings. Start and end should each increase by exactly
60 seconds; derived dates, preparation time and logs may also change.
Do not blindly retry after a timeout or unexpected result. Remove only this
test timer in OpenWebif and verify cleanup, unless the user decides to keep it.
Clear private request variables before committing.

### Isolated active timer name-edit probe

Alternatively, run `python3 scripts/active_timer_probe.py` from the repository
root. The standard-library-only script asks locally for the receiver URL,
optional credentials and a TV service reference. Password input is hidden;
Basic authentication over HTTP is unencrypted. It creates a uniquely named
five-minute active test timer approximately seven days ahead, verifies its
profile, renames it and deletes it after separate confirmations. It reads the
timer list before and after each write. On rejection, timeout, unexpected
properties or an ambiguous identity it stops without retrying or automatically
cleaning up: inspect and remove only the named test timer in OpenWebif.
The timer-list checks cannot prevent races with other receiver clients.
Run either the script or the Bruno request for a particular test, not both.

Request **11 - Edit active isolated timer** is prepared for the user-operated
test; it has not been run. Create a new, uniquely named, active but not
running, non-repeating test recording in OpenWebif, at least 24 hours ahead,
for no longer than 30 minutes. Use a name beginning `VU-MANAGER-TEST-` and
description `VU-MANAGER-DESCRIPTION-TEST`. Check the timer list immediately
before the request: the service and interval must identify exactly this test
timer, and it must have `disabled=0`, `state=0`, `justplay=0`,
`afterevent=3`, `repeated=0`, both VPS flags false, `vpsplugin_time=-1`,
empty tags and the default recording location. Stop if any field differs,
the identity is ambiguous, or the guard rejects the values.

Enter the exact receiver-returned service, begin and end timestamps and the
original name in request 11. Set `confirm` to `EDIT_ACTIVE_TIMER_TEST`, send
the single request once and immediately clear the confirmation. The request
changes only the name intentionally; it asks to retain the active state and
the specified settings. Read the timer list again and compare all properties
before and after, especially state, description, times, recurrence and VPS.
HTTP success alone is not proof of preservation. On timeout, rejection or
unexpected state, inspect the timer list and do not retry. Remove only the
isolated test timer in OpenWebif and confirm it is absent. Clear all private
request variables before committing. The script does not check the actual
receiver state and cannot protect a different timer with the same identity.
This one test cannot establish safe editing for every timer type or setting.

## Share results safely

Report the request name, HTTP status, test pass/fail, `result` boolean,
sanitized error message, whether margins matched and whether cleanup was
confirmed. Do not send complete responses or screenshots without removing
receiver addresses, credentials, service references, recording paths and
program information. If the receiver rejects a request, report that rather
than treating HTTP 200 alone as success.
