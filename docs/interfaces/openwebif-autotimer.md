# OpenWebif and AutoTimer receiver interfaces

These are backend-to-receiver interfaces. Normal clients should use the
[Home Assistant WebSocket commands](home-assistant-websocket.md) instead of
calling the receiver directly: direct calls bypass the integration's
authorization, opt-ins, identity checks and reconciliation.

## Transport and response handling

- The configured scheme, host and port form the base URL. HTTP and HTTPS are
  supported, with optional HTTP Basic authentication when a username is
  configured. Basic authentication over plain HTTP is unencrypted; use a
  trusted network and HTTPS where available.
- All requests below use HTTP `GET`, **including state-changing operations**.
  A GET method does not mean safe, idempotent or retryable here.
- The client uses a 15-second total timeout and disables redirects. OpenWebif
  JSON accepts a successful 2xx HTTP status and parses JSON even with an
  incorrect content type. The top-level value must be an object; explicit
  `result: false` is a receiver error. Expected arrays and individual entries
  are validated separately.
- Timer writes require `result: true` and a string `message`; recording
  deletion requires `result: true`. HTTP success alone does not prove a
  state change. AutoTimer requires HTTP 200, bounded XML of at most 2 MB,
  and for writes an `e2simplexmlresult` with `e2state` equal to `True`.
  XML DTDs and entity declarations are rejected.
- HTTP 401/403 is treated as an authentication failure. Other invalid HTTP,
  JSON, XML or response structures and transport timeouts are surfaced as
  errors. A failed or timed-out mutation may still have changed the receiver.

## OpenWebif JSON endpoints used

Receiver control additionally reads `/api/powerstate` and `/api/getcurrent`,
and uses `/api/powerstate?newstate=4` and `/api/zap?sRef=...` for wakeup and
channel changes; `/api/powerstate?newstate=5` requests standby. These writes
are disabled by default and have local
mock/stub test evidence and the following limited device evidence: on
2026-12-13, one separately approved wake and one separately approved channel
switch were accepted and verified by receiver reads. The current-event
validation helper was also exercised against the receiver before the switch.
Standby was restored by a separately approved request. These checks did not
exercise the Home Assistant WebSocket or dashboard workflow. In standby, the
read-only power-state response contained an explicit boolean `instandby` and
`result: true`. Wakeup from deep standby is not supported.

`/api/recordnow` starts recording the currently tuned service, not a supplied
service reference. A separately approved test on the receiver verified its
new running timer and subsequently stopped only that timer while retaining
the recording. `/api/mediaplayerplay` and `/api/mediaplayercmd` were also
tested with separate approvals, but the available player state did not
identify the selected file or establish whether a stop took effect. These
direct tests do not establish end-to-end HA or general receiver compatibility.
The native MoviePlayer instead uses `/api/zap` with a receiver-derived movie
reference and checks `/api/statusinfo`'s `currservice_filename`; pause,
resume and stop use `/api/remotecontrol` codes 119, 207 and 128. These remote
keys are global and their effect is not established by command acceptance.

`sRef` and `bRef` below are receiver-provided references. Parameters are
URL-encoded by the HTTP client. Lists can be empty, and real responses may
contain additional fields. The table describes the fields consumed by this
integration, not a complete upstream schema.

| Endpoint | Parameters sent | Expected response / use | Effect |
|---|---|---|---|
| `/api/timerlist` | None | `timers` array; used for snapshot, matching and pre/post-write checks. | Read |
| `/api/movielist` | Optional `dirname` | `movies` array; directory reads validate returned `directory`. On the tested receiver, `bookmarks` are relative directory names and are resolved against the requested `dirname`; validated absolute bookmarks remain supported. | Read |
| `/api/getlocations` | None | `locations` array of directory strings. | Read |
| `/api/epgsearch` | `search` | `events` array with event identity, service, Unix begin and duration. | Read |
| `/api/bouquets` | `stype` | `bouquets` array of `[reference, name]` pairs. WebSocket browsing requests `tv`; AutoTimer resolution requests `tv` and `radio` when needed. | Read |
| `/api/getservices` | `sRef` | `services` array with `servicereference` and `servicename`. | Read |
| `/api/epgmulti` | `bRef`, `time`, `endTime=120` | `events` array for a requested two-hour window; coverage is not assumed complete. | Read |
| `/api/timeraddbyeventid` | `sRef`, `eventid` | Explicit JSON success and message, followed by timer-list verification. | Create timer |
| `/api/timeradd` | `sRef`, `begin`, `end`, `name`, `disabled=1`; `repeated` only when nonzero | Explicit JSON success and message; new timer is requested disabled and checked afterward. | Create timer |
| `/api/timertogglestatus` | `sRef`, `begin`, `end` | Explicit JSON success and message; compare refreshed timer state. | Toggle timer |
| `/api/timerdelete` | `sRef`, `begin`, `end` | Explicit JSON success and message; also used to stop an eligible running recording before separately deleting it. | Delete timer / stop recording |
| `/api/timerchange` | `sRef`, `begin`, `end`, `channelOld`, `beginOld`, `endOld`, `name`, `description`, `disabled`, `justplay`, `afterevent`, `repeated`, `vpsplugin_enabled`, `vpsplugin_overwrite`, `vpsplugin_time` | Explicit JSON success and message; compare returned fields after either edit, allowing appended logs and expected time-related changes. Not all derived timing values are verified. | Change timer |
| `/api/moviedelete` | `sRef`; no `force` parameter | Requires explicit JSON success and a follow-up list check. Receiver deletion/trash behavior applies; recovery is not guaranteed. | Delete recording |

### Recording storage data

On 2026-12-04, a read-only check of the target receiver's `/api/movielist`
found no filesystem capacity fields. `/api/about` reported one HDD with
formatted `free`, `capacity` and `mount` fields, but no filesystem-total
field. The default recording directory lexically matched its mount, while
neither configured recording location did. A lexical path match alone does
not prove filesystem identity, particularly with symlinks or nested mounts.

The [upstream OpenWebif implementation](https://github.com/E2OpenPlugins/e2openplugin-OpenWebif/blob/master/plugin/controllers/models/info.py)
calculates the HDD's free value from `statvfs` but its capacity from the
physical disk size, not the filesystem total; both are formatted and rounded.
That upstream source is not proof of the exact implementation on the tested
receiver. Neither source establishes reliable used, free and total filesystem
space for an arbitrary selected recording directory. The integration therefore
does not present these HDD values as recording-folder storage statistics.

The timer-change client sends the preserved description and disabled state,
plus `justplay=0`, `afterevent=3`, `repeated=0`, `vpsplugin_enabled=0`,
`vpsplugin_overwrite=0` and `vpsplugin_time=-1`. These values are appropriate
only for the narrowly eligible profile checked by the backend. A prior
isolated edit that omitted fields cleared a description and changed a VPS
setting; do not generalize this request to arbitrary timers.

A minimal synthetic EPG response illustrates the raw-to-public conversion:

```json
{
  "events": [{
    "id": 123,
    "sref": "SERVICE_REFERENCE",
    "sname": "Example channel",
    "title": "Example programme",
    "begin_timestamp": 1900000000,
    "duration_sec": 3600
  }]
}
```

The integration calculates `end_timestamp` as begin plus duration and adds a
timer status. Optional `shortdesc` and `longdesc` become `null` if absent.
The response above is illustrative, not receiver evidence.

## AutoTimer XML endpoints used

| Endpoint | Parameters sent | Expected response / use | Effect |
|---|---|---|---|
| `/autotimer` | None | `<autotimer version="...">` containing `<timer>` rules with unique numeric IDs, `name`, `match`, and `enabled="yes"` or `"no"`. | Read |
| `/autotimer/get` | None | `<e2settings>` entries; `version` and `api_version` are extracted when present. | Read |
| `/autotimer/edit` | Create: `name`, `match`, `enabled`; edit: `id`, `name`, `match`; toggle: `id`, `enabled`. | Explicit XML success; reload and compare visible rule fingerprints. | Create, edit or toggle rule |
| `/autotimer/remove` | `id` | Explicit XML success; reload and verify removal and unaffected rule fingerprints. | Delete disabled rule |

All writes require user confirmation and an administrator's explicit,
default-off acceptance of the hidden VPS risk below. Separate default-off options control
disabled-rule management and active-rule creation, editing and toggling.
Only configuration format 7 and API 1.3 with recognized visible attributes and
children throughout the document are eligible. Matching version numbers are
not proof that a receiver fork behaves identically; verify the receiver first.
New rules inherit receiver defaults and duplicate names or match strings are
rejected. No endpoint here triggers a scan.

The visible rule fingerprint does not establish preservation of every receiver
setting. In the inspected receiver's AutoTimer API 1.3, the rule XML omits
`vps_overwrite` when VPS is disabled, even though its configuration parser can
read that combination. The edit handler clears that value for the edited rule,
and mutations write the entire configuration through a serializer that also
omits it in that combination. A list comparison cannot detect this potential
loss, including on other rules. This limitation also applies to the existing
disabled-rule operations; no receiver write was performed to test it. Do not
rely on these operations to preserve such hidden settings. Risk acceptance
does not make the hidden values visible or prevent their loss.

For display, nested `e2service` and `bouquet` references are resolved against
the receiver's bouquet and service lists using exact reference equality only.
Service names are looked up across at most 32 bouquets, with no more than four
service-list requests in flight, and the complete lookup is bounded to ten
seconds. Missing references, completed lookups with no exact match, and
unavailable lookups have distinct display states; raw references are never
returned to the browser. A rule with no `from`/`to` values is shown as
unrestricted in time. Both values must be valid `HH:MM` times to display a
range; partial or invalid values are explicitly unknown.

## Evidence and tools

The [safety and evidence reference](safety-and-evidence.md) distinguishes
local automated tests from isolated receiver probes and outstanding
Home Assistant acceptance. Consult [Bruno's safety instructions](../../bruno/README.md)
before any probe; a write requires separate approval and a disposable,
uniquely identified test object. Never publish raw receiver URLs, credentials,
paths, references or programme data.
