# Safety, time semantics and evidence

## Authorization and opt-ins

All integration WebSocket commands require an authenticated Home Assistant
connection. Every mutation is additionally guarded server-side by
HA-wide entity control permission and the relevant integration option. Timer,
recording and AutoTimer writes require `confirm: true`; channel switching
requires explicit confirmation when waking from standby. Standard users and administrators qualify; read-only users and users
with partial entity control do not. Administrators manage the options, which
are off by default:

| Option key | Enables |
|---|---|
| `enable_epg_timer_create` | EPG-associated timer creation |
| `enable_timer_management` | Manual creation and eligible manual/EPG toggle/delete |
| `enable_timer_edit` | Eligible timer rename |
| `enable_timer_reschedule` | Time change when timer edit is also enabled |
| `enable_autotimer_management` | Disabled AutoTimer rule create/edit/delete |
| `enable_autotimer_activation` | Active rule creation and editing; rule status changes |
| `accept_autotimer_vps_risk` | Additional prerequisite for every AutoTimer write; accepts possible loss of hidden VPS override settings in any rule |
| `enable_recording_delete` | Eligible completed recording deletion |
| `enable_recording_stop_delete` | Eligible running recording stop and deletion |
| `enable_recording_stop` | Eligible running recording stop without file deletion |
| `enable_instant_recording` | Instant recording of a current event on the tuned TV service |
| `enable_recording_playback` | Native TV playback of uniquely identified completed TS recordings |
| `enable_receiver_control` | Wake from standby and switch to a currently airing TV event |
| `enable_receiver_power` | Confirmed standalone wake from or entry into standby |

Enable a capability only after verifying it on the specific receiver with
separately approved, isolated test data and confirmed cleanup. A capability
flag or an HTTP 200 does not establish safety for arbitrary receiver
versions, object profiles or client workflows. Credentials remain in the
Home Assistant config entry and are not passed to the card. Do not include
receiver addresses, credentials, raw service references, recording paths,
programmes or action tokens in shared examples, screenshots or logs.

## State changes and uncertainty

Receiver writes are HTTP GET requests. The integration rechecks identity and
receiver state and, for supported operations, verifies the result afterward.
This reduces risk but does not make the receiver operation atomic: another
receiver client can change state between checks.

- Timer actions use freshly derived opaque tokens and reject stale,
  ambiguous or ineligible identities. A matching token does not override
  control authorization, opt-ins or confirmation.
- EPG timer creation rechecks the event and timer list; manual creation
  verifies the service and interval. A successful response is not enough:
  the resulting timer must be found in the refreshed list.
- Running recording deletion stops the uniquely associated non-repeating
  timer, verifies the stop, rechecks the recording, and only then requests
  deletion. A partial failure can leave a stopped but undeleted recording.
  Deletion may be permanent and does not guarantee trash or recovery.
- Standalone stopping uses a separately signed token, verifies the timer
  disappeared and the selected recording remains, and never requests file
  deletion. Instant recording checks the tuned channel and selected current
  event, rejects duplicate or uncertain timers, and verifies the returned
  timer is uniquely running. Neither check is atomic with external clients.
- AutoTimer changes compare visible rule state before and after the write.
  The receiver may omit a VPS override value when VPS is disabled, so this
  comparison cannot detect its loss, including in other rules. The separately
  acknowledged risk applies even to disabled-rule creation and deletion.
  Unknown visible configuration profiles block all writes; scans remain
  outside scope. API version alone does not establish receiver compatibility.
- Receiver channel changes recheck TV bouquet membership, event identity and
  time, power state, and the resulting service. Wakeup requires confirmation;
  a failed or unverified wake or channel change blocks receiver control until
  reload. External receiver actions can still race these checks.
- Standalone power changes require separate opt-in and confirmation, check
  the confirmed prior state immediately before writing, and verify the new
  standby state. They share the receiver lock and uncertain-result guard.
- Native playback requires an awake receiver, a fresh unique recording
  identity, and a separately signed token. The selected filename is checked
  after starting and before every remote key. Pause, resume and stop are
  global remote keys: acceptance does not verify playback state or exclude a
  race with another receiver client or dialog.

Local tests verify standard-user actions and read-only denial, that duplicate
recording paths or references suppress actions, and that AutoTimer token
checks use the freshly read rule fingerprints.

On timeout, unexpected response or failed verification, inspect current
receiver state before doing anything else; **never blindly retry**. Timer
uncertainty is tracked in memory for affected identities or services;
recording and AutoTimer uncertainty can block further actions. These
in-memory safeguards do not survive integration reload or restart. Reloading
is not evidence that a write failed or that it is safe to repeat.

## Time and recurrence

- EPG and receiver timer times use Unix seconds. EPG windows are two elapsed
  hours; requested day offsets are multiples of 86,400 seconds. Consequently,
  the same elapsed offset across a daylight-saving transition need not have
  the same local wall-clock time.
- Manual creation and rescheduling accept `YYYY-MM-DDTHH:MM` in the Home
  Assistant time zone. Nonexistent or ambiguous DST times are rejected, as
  are starts within 60 seconds and nonpositive intervals.
- Recurrence is a seven-bit Monday-first mask: Monday is 1, Tuesday 2, and
  Sunday 64; 0 means non-repeating. A recurring timer's start date must be a
  selected weekday. Home Assistant and the receiver must use the same time
  zone for recurring creation.
- Receiver recording margins and conflicts are receiver-owned. Overlap
  checks in the integration are conservative and do not establish all
  cross-service tuner conflict behavior.

## Evidence levels and limitations

On 2026-12-13, with separate approval for each receiver write, one wake from
standby and one switch to a currently airing TV service were accepted and
verified by fresh power-state and current-service reads. Before switching,
the integration's current-event validation was run against the receiver.
Standby was then restored with a separately approved receiver request and
verified by a fresh power-state read. The receiver reported no active recording
before and after each operation; the timer checks found no imminent one-off
timer. These were direct receiver/client checks, not an end-to-end Home
Assistant WebSocket or dashboard acceptance test. They do not establish
compatibility with other receivers or guarantee conflict-free operation.

Local automated tests cover standby consent, authorization, event validation
and uncertain writes using mocks or a local HTTP stub. Obtain separate
approval for each receiver write. The standalone power command has been
tested through Home Assistant and the HTTP client against a local stub, not
end-to-end on the real receiver. Full power-off wakeup is unsupported.

In a subsequent receiver test, separately approved requests started an
instant recording on the already tuned current TV service and stopped its
uniquely identified non-repeating timer without deleting the recording.
Fresh reads confirmed the running timer, then its removal and the retained
file. The test recording was later separately approved for deletion, removed,
and no longer listed. These were direct receiver requests, not an end-to-end
test of the new HA commands.

A separately approved player test started that recording and the media player
became active, but the inspected responses did not identify the playing file
or report whether playback was stopped. A separately approved global stop
was accepted but could not be verified; a subsequent separately approved
player exit was verified. The receiver was restored to standby with a
separately approved and verified request.

In a subsequent separately approved native MoviePlayer test, the receiver
reported the selected recording's exact filename after playback start. The
user confirmed that playback was visible, that a separately approved pause
stopped the picture, and that a separately approved resume continued it.
A separately approved stop removed the active filename; the user observed
the recording selection screen with live TV in the background. The receiver
was then returned to standby with separate approval. These direct receiver
tests do not establish HA dashboard acceptance or automatically verify the
pause state.

A subsequent isolated test exercised Home Assistant WebSocket commands
through the real HTTP client against a local receiver stub, including wake
confirmation and rejection of a future event. A browser check used the actual
card with simulated replies, not the live receiver. The installed Home
Assistant instance did not recognize the new receiver status command and
reported stale receiver data; during this check the receiver's read-only
power endpoint also timed out. These results do not establish real
dashboard-to-receiver behavior.

| Evidence | What it establishes | What it does not establish |
|---|---|---|
| Source and local automated tests | Implemented schemas, guards, parsing and representative simulated behavior. | Actual behavior on every receiver or a real HA dashboard-to-receiver workflow. |
| Sanitized isolated receiver probes | Specific reported or observed read/write behavior on the tested device and profile. | General compatibility, all fields, all recurrence combinations, future versions or all conflict/trash scenarios. |
| Real Home Assistant end-to-end acceptance | The particular tested dashboard-to-receiver workflow and environment. | Other environments or profiles. This acceptance remains open for the documented actions. |

On 2026-12-03, real HA checks covered one disabled manual timer and one EPG
timer creation and cleanup. The EPG timer showed five minutes of pre-margin
and ten minutes of post-margin for that event. Its first cleanup attempt
failed for an unknown reason; read-only checks preceded a separately approved
successful retry. Other profiles and HA workflows remain unverified. See
[receiver acceptance](../device-acceptance.md).

On 2026-12-04, a disabled AutoTimer rule was created and removed through
real HA with separate approvals. An intermediate fingerprint discrepancy
for an existing rule was unexplained; the four original serialized rule
fingerprints matched the initial snapshot after cleanup. Editing remains
unverified in this workflow. The observed receiver's rule XML did not contain
populated service names, and its rule references did not match the listed TV
bouquet services. Do not treat unresolved references as channel names.

On 2026-12-04, a disabled manual recurring timer was verified in HA and in
the receiver as Saturday mask `32`, then removed after separate approval.
Read-only recording sorting worked in HA; selecting a configured folder
returned an unavailable warning and retained the standard-folder data.
After the receiver confirmed deletion, HA still displayed the cached timer
snapshot after refresh/reload at that time. The later deployed-refresh
reconciliation is recorded below. Further timer profiles, folder navigation
and destructive recording tests remain open.

After the refresh fix was deployed to the HA test system, an explicit card
refresh showed the three pre-existing timers and no longer showed the deleted
recurring test timer, matching the receiver list previously confirmed after
cleanup. The previously approved disabled manual C2 test timer was then
created once; HA verified and displayed its requested five-minute interval.
Actual recording margins remain unverified because this disabled test timer
has not recorded. After separate cleanup approval, the card reported its
removal and the refreshed timer list returned the three pre-existing timers.

On 2026-12-04, a separate disabled AutoTimer test rule was created, its search
text was changed, and it was removed, each with specific approval. HA
reported verification and the list returned to the four original rules. The
test rule had no service/bouquet filters; this does not verify editing
existing rules or resolving service references to channel names. A read-only
expanded view of an active rule showed technical search/schedule fields and
sender/bouquet counts, not a readable time-range or channel-name summary; the
active rule was left unchanged.

The recording-folder check was repeated read-only: the "Filme" selection
returned the standard-folder fallback and "Serien" returned no recordings;
both displayed the unavailable warning. Title sorting continued to work on
the fallback list. No recording actions were taken, and the preserved B test
recording remains untouched.

On 2026-12-03, the target receiver's read-only `/api/about` response identified
a Vu+ Uno 4K with VTi 15.0.04, OpenVuPlus 3.0 and OpenWebif 1.2.8. The
previously user-reported OpenWebif version was 1.2.0; the reason for the
difference is unknown. AutoTimer discovery reported API 1.3 and configuration
format 7, not a verified plugin package release. Compatibility beyond the
tested receiver remains unverified.

The target receiver's AutoTimer source and current rule XML were inspected
read-only for the VU-6 implementation. The API reports VPS unavailable and the
saved configuration contained no active VPS rules or disabled-VPS overwrite
combination at that time; this does not prove all in-memory settings or other
receivers are safe. The new active operations and expanded rule profiles have
local automated coverage only and have not received receiver/HA acceptance.

Read-only TV bouquet/EPG windows and isolated EPG, manual and recurring timer,
disabled AutoTimer and recording operations have device evidence, with the
limitations described in [receiver acceptance](../device-acceptance.md).
Radio bouquet/EPG selection is an optional read-only path; observed radio EPG
data was empty. When the option is disabled, EPG search only returns services
verified through TV bouquets; both search-result eligibility and the timer
write endpoint enforce TV-only EPG timer creation. Radio browsing does not
offer timer creation, and manual timer services remain TV-only.
Specific enabled/disabled one-off default-profile edits, selected recurring
edits and disabled VPS edits have been observed. The integration supports
renaming selected recurring and disabled VPS profiles and shifting them one
minute later under additional guards. Other time changes for these profiles
and general and running timer editing remain unsupported or unverified.
EPG-associated one-time timer toggling is implemented and locally tested, but
has not been verified on the receiver; its HA acceptance remains open.
A bounded
current/next EPG observation is not proof that the receiver returned every
event. Trash behavior and conflict handling are not universal guarantees.

For planned future receiver checks, follow the
[Bruno safety and setup instructions](../../bruno/README.md) and obtain
fresh approval before each write. Store only sanitized findings in versioned
documentation.

Phase C was administratively closed on 2026-12-04 by user direction, with
unchecked tests explicitly remaining unaccepted. Any new receiver mutation
requires separate approval for a named object, exact operation and cleanup.
Keep the preserved B test recording and existing active timers untouched
unless the user names and approves a specific operation for them.
