# Runtime Validation Report

**Date:** 2026-11-30  
**Scope:** Current read-only Vu+ Manager integration and dashboard card.

## Verdict

**NEEDS SIGNOFF** — automated read-only tests passed, but this is not a
complete Phase 6 acceptance. Receiver API contracts, automated tests on Home
Assistant 2026.11.3, a fresh HACS installation, the official HACS validator,
and planned write features remain unverified. The browser checks below used
simulated Home Assistant responses, not a running Home Assistant instance and
receiver.

On 2026-11-30, the user reported that the integration runs in a test instance,
the log currently has no errors, and the configured HACS custom repository
successfully updates the integration. The user also reports HA 2026.11.3 and
successful receiver connection, EPG search, recordings list, status display,
and desktop dashboard checks. These are user-reported results, not independent
automated or endpoint-contract verification.

| Tier | Result | Evidence |
|---|---|---|
| Home Assistant integration setup | PASS in test harness | Config-entry setup, reload, unload, and static resource tests. Not a standalone HA startup. |
| Python tests | PASS, exit 0 | `.venv/bin/python -m pytest -q --tb=short`: 34 passed, 0 failed, 0 skipped. |
| JavaScript tests | PASS, exit 0 | `node --test tests/frontend/card.test.cjs`: 3 passed, 0 failed, 0 skipped. |
| Browser checks | PARTIAL | Integrated Playwright browser, desktop 1280×800 and mobile 375×800; local card assets and simulated WebSocket results. No standalone test-runner exit code. |
| Package checks | PARTIAL | Python syntax, JSON parsing, required runtime files, JavaScript syntax, and `git diff --check` passed. No official HACS validator run. |
| HACS update | USER-REPORTED PASS | The user reports a successful update through the configured custom repository; fresh installation and official validation remain unverified. |
| Receiver and target HA | PARTIAL, user-reported | Read-only checks on HA 2026.11.3 as described above; timer matching, mobile dashboard and receiver API contracts remain unverified. No independent device requests or writes were performed; see [device acceptance](device-acceptance.md). |

## Environment and test boundaries

- Python 3.13, Home Assistant 2025.4.4, pytest 8.3.5, Node.js 24.22.1.
- The Python and JavaScript suites were rerun on 2026-11-30 with the counts
  and exit codes above against HA 2025.4.4. They do not independently verify
  the version or behavior of the user's test instance.
- Docker is installed but its daemon was unavailable. Docker is not required
  for the planned receiver-stub tests and was not used.
- The local Node.js Playwright package is not installed. The integrated
  Playwright browser was used instead, with a temporary local HTTP server
  stopped after the checks. No browser-runner package was installed.
- The read-only integration test uses a local OpenWebif HTTP stub and an
  authenticated Home Assistant test WebSocket. It covers rejected and
  accepted receiver credentials, configuration, EPG lookup with timer
  matching, recording metadata, hidden paths, capability status, and unload.
- Browser checks cover connected status, EPG search, timer status, recording
  rendering without HTML injection, German language, stale/empty states, and
  mobile width. They do not prove Home Assistant dashboard registration or
  device compatibility.
- The HACS command-line validator is not installed. No independent HACS
  fresh-installation, release, update, or publication check was performed
  during automated validation. Static checks do not replace HACS validation;
  the successful update was reported separately by the user.

## Uncovered acceptance journeys

Manual/repeating timer operations, recording deletion or stopping, and
AutoTimer rule management cannot be tested because they are not implemented.
The original plan's write, confirmation, permission, and persistence journeys
therefore remain open rather than passing by default. Independent end-to-end
testing against the actual receiver and intended HA version requires access
and explicit approval; no production data may be modified.

The user also reports that EPG result titles in the card cannot be selected
in desktop Safari and that manual dashboard JavaScript registration is
cumbersome. These usability issues remain open; the selection issue has not
been independently reproduced or diagnosed.
