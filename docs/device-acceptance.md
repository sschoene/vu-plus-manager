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
  reported the successful read-only checks listed below. No receiver response
  fixtures were provided. This is user-reported operational evidence, not
  independent receiver acceptance.

## Read-only checks

With explicit permission and access to the target receiver, record the actual
receiver model, image, OpenWebif version, Home Assistant version, and the
results of connection, timer-list, recording-list, and EPG-search checks.
Do not record credentials, tokens, private addresses, or private program data.

| Check | Result |
|---|---|
| Receiver connection | User reports success; transport and authentication not independently verified |
| Default recording list | User reports success; response contract not independently verified |
| EPG search | User reports success; response contract not independently verified |
| Timer-list response and EPG timer matching | Not independently verified |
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

No receiver mutation was performed during this validation. Timer creation,
editing, and deletion, recording stop/deletion, and AutoTimer rule management
are not implemented and remain unavailable. Test these only after their
receiver-specific operations are verified and the user explicitly authorizes
the use of isolated test timers and test recordings.

Do not alter existing production timers or recordings. After approval, record
the operation, result, cleanup, and receiver behavior without sensitive data.
Until then, device acceptance and the corresponding feature requirements
remain open.
