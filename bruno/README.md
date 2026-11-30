# Bruno receiver checks

These collections prepare Phase 2 OpenWebif contract checks. They do not
enable timer creation in the Home Assistant integration. The receiver's
response shapes and write behavior remain unverified until tested.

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

## Share results safely

Report the request name, HTTP status, test pass/fail, `result` boolean,
sanitized error message, whether margins matched and whether cleanup was
confirmed. Do not send complete responses or screenshots without removing
receiver addresses, credentials, service references, recording paths and
program information. If the receiver rejects a request, report that rather
than treating HTTP 200 alone as success.
