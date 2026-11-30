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

## Share results safely

Report the request name, HTTP status, test pass/fail, `result` boolean,
sanitized error message, whether margins matched and whether cleanup was
confirmed. Do not send complete responses or screenshots without removing
receiver addresses, credentials, service references, recording paths and
program information. If the receiver rejects a request, report that rather
than treating HTTP 200 alone as success.
