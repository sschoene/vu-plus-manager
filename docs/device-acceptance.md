# Receiver Acceptance

Status: **Not completed**. This document records outstanding device validation;
it is not evidence that the operations below work on the target receiver.

## Known environment

- Expected image: VTi 15.0.04 / OpenVuPlus 3.0.
- Expected OpenWebif: 1.2.0.
- AutoTimer is reported to be installed; its version and API are unverified.
- The user reported no errors in a Home Assistant test instance, but no
  version-specific test results or receiver response fixtures were provided.

## Read-only checks

With explicit permission and access to the target receiver, record the actual
receiver model, image, OpenWebif version, Home Assistant version, and the
results of connection, timer-list, recording-list, and EPG-search checks.
Do not record credentials, tokens, private addresses, or private program data.

| Check | Result |
|---|---|
| HTTP or HTTPS connection and authentication | Not independently verified |
| Timer and default recording list responses | Not independently verified |
| EPG search and event/timer matching | Not independently verified |
| Dashboard resource and card on target HA | Not independently verified |
| AutoTimer version and API | Not verified |

## Write and deletion checks

No receiver mutation was performed during this validation. Timer creation,
editing, and deletion, recording stop/deletion, and AutoTimer rule management
are not implemented and remain unavailable. Test these only after their
receiver-specific operations are verified and the user explicitly authorizes
the use of isolated test timers and test recordings.

Do not alter existing production timers or recordings. After approval, record
the operation, result, cleanup, and receiver behavior without sensitive data.
Until then, device acceptance and the corresponding feature requirements
remain open.
