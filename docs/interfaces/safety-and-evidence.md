# Safety, time semantics and evidence

## Authorization and opt-ins

All integration WebSocket commands require an authenticated Home Assistant
connection. Every mutation is additionally guarded server-side by
administrator authorization, `confirm: true` and the relevant integration
option. Options are off by default:

| Option key | Enables |
|---|---|
| `enable_epg_timer_create` | EPG-associated timer creation |
| `enable_timer_management` | Manual creation and eligible toggle/delete |
| `enable_timer_edit` | Eligible timer rename |
| `enable_timer_reschedule` | Time change when timer edit is also enabled |
| `enable_autotimer_management` | Disabled AutoTimer rule create/edit/delete |
| `enable_recording_delete` | Eligible completed recording deletion |
| `enable_recording_stop_delete` | Eligible running recording stop and deletion |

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
  administrator authorization, opt-ins or confirmation.
- EPG timer creation rechecks the event and timer list; manual creation
  verifies the service and interval. A successful response is not enough:
  the resulting timer must be found in the refreshed list.
- Running recording deletion stops the uniquely associated non-repeating
  timer, verifies the stop, rechecks the recording, and only then requests
  deletion. A partial failure can leave a stopped but undeleted recording.
  Deletion may be permanent and does not guarantee trash or recovery.
- AutoTimer changes are restricted to disabled rules and compare rule state
  before and after the write; active rules and scans are outside scope.

Local tests verify that duplicate recording paths or references suppress
actions and that AutoTimer token checks use the freshly read rule fingerprints.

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
snapshot after refresh/reload; do not retry writes until state reconciliation
is understood. Further timer profiles, folder navigation and destructive
recording tests remain open.

On 2026-12-03, the target receiver's read-only `/api/about` response identified
a Vu+ Uno 4K with VTi 15.0.04, OpenVuPlus 3.0 and OpenWebif 1.2.8. The
previously user-reported OpenWebif version was 1.2.0; the reason for the
difference is unknown. AutoTimer discovery reported API 1.3 and configuration
format 7, not a verified plugin package release. Compatibility beyond the
tested receiver remains unverified.

Read-only TV bouquet/EPG windows and isolated EPG, manual and recurring timer,
disabled AutoTimer and recording operations have device evidence, with the
limitations described in [receiver acceptance](../device-acceptance.md).
Specific enabled/disabled one-off default-profile edits, selected recurring
edits and disabled VPS edits have been observed. The integration supports
renaming selected recurring and disabled VPS profiles and shifting them one
minute later under additional guards. Other time changes for these profiles
and general and running timer editing remain unsupported or unverified.
A bounded
current/next EPG observation is not proof that the receiver returned every
event. Trash behavior and conflict handling are not universal guarantees.

For planned future receiver checks, follow the
[Bruno safety and setup instructions](../../bruno/README.md) and obtain
fresh approval before each write. Store only sanitized findings in versioned
documentation.
