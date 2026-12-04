# Runtime Validation Report

## Consolidated plan C1: local preflight (2026-12-03)

- Focused timer checks passed: 27 Python tests and 6 card tests, with no
  failures or skips. They exercise local fixtures and HTTP receiver stubs,
  including authorization, creation, conflicts, uncertainty and confirmation.
- After the initial local preflight, the user shared the actual HA dashboard.
  The timer tab displayed four timers and the manual creation dialog showed
  that new timers are disabled and use the HA time zone. Subsequently one
  approved manual test timer was created and, with separate approval, removed
  through the card. See [Receiver acceptance](device-acceptance.md). Other
  real HA-to-receiver acceptance and receiver margin behavior remain open.
- A separately approved EPG creation was verified through the real card,
  showing five minutes of pre-margin and ten minutes of post-margin for that
  event. The first cleanup attempt failed with unknown cause; after a
  read-only state check and fresh approval, a second attempt succeeded and
  the receiver list confirmed the test timer absent. See
  [Receiver acceptance](device-acceptance.md) for limitations.
- A separately approved Saturday-only manual timer was verified disabled in
  HA and independently as receiver recurrence mask `32`. The card did not
  expose recurring-timer deletion; after separate approval, a single exact
  receiver deletion succeeded and identity checks confirmed the three
  pre-existing receiver timer identities remained. A later HA refresh and
  full browser reload still showed the old four-item coordinator snapshot.
  This was the state then; the deployed-refresh reconciliation is recorded
  below. Read-only
  recording title sorting worked; folder navigation returned an unavailable
  warning and fell back to the standard-folder list. These observations do
  not close C1 or C3.

## Consolidated plan C1/C2: deployed refresh and manual interval (2026-12-04)

- After the refresh fix was deployed to the HA test system, the explicit
  dashboard refresh returned the three pre-existing timers and no longer
  showed the stale recurring test timer. This matched the receiver list
  previously confirmed after cleanup.
- The previously approved disabled manual timer test was then created once
  on Das Erste HD for 2026-12-13 12:00–12:05 Europe/Berlin. The card reported
  it updated and verified, and the fresh list displayed the requested
  interval and disabled state.
- The displayed interval is verified for this timer; actual recording
  margins remain unverified because this disabled timer has not recorded.
  After separate cleanup approval, the card reported its removal and the
  refreshed list returned the three pre-existing timers; no other timer was
  changed.

## Consolidated plan C4: disabled AutoTimer edit (2026-12-04)

- With separate approval for each operation, a unique disabled test rule was
  created, its search text was changed, and it was deleted. The HA card
  reported creation, edit and cleanup verified; after cleanup its list
  returned to the four original rules.
- The test rule had no sender or bouquet filters. This does not verify edits
  to existing receiver rules, time/channel criteria or channel-name
  resolution. Existing rules were not changed.
- A read-only expansion of an existing enabled rule showed technical search
  and schedule criteria plus sender/bouquet counts, but no readable
  time-range or channel-name summary. The rule was not changed.

## Consolidated plan C3: folder navigation retest (2026-12-04)

- After the refresh update, selecting "Filme" fell back to the standard list
  (23 items); selecting "Serien" returned no recordings. Both showed the
  folder-navigation-unavailable warning.
- Title sorting returned the 23 fallback items in ascending order. The card
  was restored to the standard-folder view (20 items). No recording action
  was taken; the preserved B test recording remains untouched.

## Consolidated plan D2: complete local regression suites (2026-12-04)

- `.venv/bin/python -m pytest -q`: exit code 0, 276 passed, 0 failed.
- `node --test tests/frontend/*.test.cjs`: exit code 0, 71 passed, 0 failed,
  0 skipped. The suite logs expected errors for negative-path tests.
- These local results do not replace the remaining real HA/receiver acceptance
  for C1–C7.

## Phase C closure decision (2026-12-04)

- At the user's direction, Phase C is administratively closed with
  outstanding tests documented. This is not an acceptance pass; the
  unchecked C1–C7 criteria remain unaccepted.
- Further receiver writes require separate approval naming the disposable
  timer/recording/rule, the exact operation, and its cleanup. The preserved
  B test recording and existing active scheduled timers remain untouched.
- Folder navigation still fails for the tested receiver, and actual manual
  recording margins and several timer/recording write workflows remain
  unverified. See [Receiver acceptance](device-acceptance.md).

## Consolidated plan A: dashboard follow-up (2026-12-03)

- The user reports passing the requested dashboard checks except text selection,
  focus order, AutoTimer details and timer enable/disable. See
  [receiver acceptance](device-acceptance.md) for the scope and missing details.
- Card text selection is now explicitly enabled, including the WebKit property.
  In a synthetic Chromium page with selection disabled on a parent, overriding
  the card style enabled mouse selection. This does not reproduce or verify the
  user's Safari/real-HA issue. In the same synthetic browser, Tab reached the
  EPG load button from the hours selector when the button was enabled.
- Automatic storage-mode resource registration uses the Lovelace resource
  collection; YAML remains manual. This internal collection's long-term
  stability is not guaranteed. Local lifecycle and YAML tests do not establish
  target-HA installation, browser caching, or cold-load behavior.
- Regression suites passed: 179 Python tests and 59 Node tests, exit code 0.
- No receiver writes were performed during the follow-up. Unresolved usability
  and timer-profile questions remain open; no real-HA release signoff is claimed.

## Consolidated plan A: read-only validation (2026-12-03)

- The receiver's read-only HTTP API and the integration client/parsers
  returned valid timer, recording, EPG and AutoTimer data. Four bounded EPG
  windows were checked for membership, overlap and grouping. See
  [receiver acceptance](device-acceptance.md) for counts and limitations.
- The browser page available in this session was a standalone synthetic card,
  not an authenticated Home Assistant instance. Actual HA startup, resource
  loading, dashboard behavior and desktop Safari remain unverified; the
  synthetic page does not upgrade the HA acceptance status. The user
  confirmed that the actual HA dashboard is inaccessible from this session.
- No application or receiver writes were performed. Node 24.22.1 was
  available; the Docker daemon was unavailable. No new integration or E2E
  test suite was run as part of this read-only device probe.

**Verdict: receiver read-only evidence partial; real HA acceptance pending.**

## HACS release automation

- Added automatic PR/main/manual validation and a reusable check workflow:
  Python/Node suites, package/version checks, source syntax, official HACS and
  Hassfest actions. Checkouts and HACS `REPOSITORY_REF` select the workflow SHA.
  Official validator failures are not ignored.
- Added a main-only, manually dispatched release workflow. It reuses all
  checks, derives prerelease state from the version, rejects mismatches,
  existing tags/drafts/releases and an advanced `main`, and creates only a
  draft at the tested SHA. Write permission is confined to the draft job.
  No version edit, commit, tag replacement, latest promotion or publication
  happens automatically.
- Added a pinned Python test baseline, weekly Actions update proposals, an
  original local 256x256 PNG brand icon and maintainer release instructions.
  The manifest remains **0.1.0**, with the user's `@sschoene` codeowner retained;
  HACS now declares the locally tested HA **2025.4.4** minimum.
- New tests initially failed because the helpers did not exist. Now **14
  focused Python tests** cover version/package failures and **7 Node tests**
  cover draft-only requests, prerelease flags, exact target SHA, duplicate
  tags/drafts (including pagination), moved main and API failure handling.
- Full canonical suites: **169 Python / 49 Node tests**, both exit 0, no
  failures or skips. Package preflight emits `version=0.1.0` and
  `prerelease=false`. Python compilation and all bundled JS/helper syntax
  checks pass.
- **actionlint 1.7.12** passes both workflows (exit 0). Its official macOS
  arm64 download was SHA-256 verified before use. Test dependency installation
  dry-run succeeds without modifying the existing environment.
- **Not run:** official HACS/Hassfest container checks (no running local
  Docker daemon), a fresh Linux CI installation, any remote workflow,
  release creation/publication or actual HA/HACS acceptance. The first
  GitHub run must pass after these files are pushed. Upstream validator
  images roll independently of the pinned action wrapper commits.
- No receiver requests, runtime storage changes or HA configuration changes.
  Existing visual/runtime acceptance evidence below remains historical, not
  re-executed or upgraded to production acceptance by the new workflows.

**Verdict: release automation locally verified; first GitHub checks and
real HA/HACS release signoff remain pending.**

## Release workflow CI follow-up (2026-12-03)

- Attached logs identify the initial failures: 21 Python tests raised
  `pytest_socket.SocketBlockedError`; Hassfest rejected undeclared `http` and
  the pinned `defusedxml==0.7.1` requirement; HACS rejected missing GitHub
  repository description and topics. Hassfest also warned that the
  config-entry-only integration did not declare `CONFIG_SCHEMA`; HACS warned
  that integration categories were absent.
- Added an autouse test fixture that re-enables sockets only for existing
  tests explicitly marked `enable_socket`, after Home Assistant's setup hook,
  then restores socket blocking. Unmarked tests remain network-blocked.
- Declared `http` as an integration dependency and changed `defusedxml` to
  `>=0.7.1` as required by Hassfest. Declared the valid
  `media_entertainment` integration category and config-entry-only schema to
  remove the reported warnings.
- HACS description/topics live in GitHub repository settings, not repository
  files. Set the description to **"Home Assistant integration for managing
  Vu+ receiver EPG, timers, recordings and AutoTimer through OpenWebif."**
  and add topics `home-assistant`, `home-assistant-integration`, `vuplus`,
  `enigma2`, `openwebif`. Current public API metadata confirms the description
  is absent; the attached HACS run confirms there are no valid topics.
- The log archive contains no unresolved failures from the Node test job.
  The updated suite passes locally with `CI=true`: **169 passed**; the
  previously failing HTTP-stub/client/lifecycle subset passes **44 passed**.
  Node remains **49 passed**, and package preflight/syntax checks pass.
  HACS/Hassfest should be rerun after the fixes and repository metadata update.

## Reference-inspired visual refinement (2026-12-01)

- Added decorative inline icons and underlined active tabs, outlined list-count
  chips, bordered filter toolbars, aligned metadata/status badges, consistent
  disclosure chevrons and quieter secondary actions. Light/dark colors use
  Home Assistant theme variables; no external assets, dependencies, storage,
  API contracts or destructive confirmation behavior changed.
- Canonical suites: **155 Python / 42 frontend tests**, both exit 0 with zero
  failures or skips. Two new behavior tests first failed without the change
  and now cover enabled/disabled/unknown badges with retained metadata and
  connection-indicator loading transitions. Existing permission, confirmation,
  uncertainty and plain-text rendering regressions pass with the new markup.
- Changed frontend module syntax and scoped whitespace checks pass.
- Integrated Playwright checked **32 combinations**: four panels at widths
  **320, 375, 768 and 1440** in **light and dark** themes. Each had one visible
  main panel, no horizontal overflow, four decorative navigation icons and
  visible buttons at least 44 pixels high.
- At 320 pixels, expanded timer name/time controls, recording details/actions,
  and AutoTimer create/edit forms fit without horizontal overflow. The manual
  dialog was 282 pixels wide, preserved its draft, trapped reverse-Tab focus,
  closed on Escape and returned focus to its opener.
- Input/results survived tab changes; Home/End navigation still worked.
  A 350-pixel card in a desktop viewport used two navigation columns without
  overflow. Synthetic stale replies hid manual creation and timer/recording
  actions and used unknown-state badges rather than fresh active styling.
- A desktop element screenshot also confirmed the four-column underlined
  navigation and right-aligned badges. Browser checks used the actual packaged
  modules with **synthetic HA replies and a minimal ha-card host**, not the
  user's live HA instance. No receiver requests were made.

**Verdict: scoped visual refinement PASS; real-HA acceptance remains open.**
The temporary preview server was stopped after validation.

## Phase 6: Local delivery validation (2026-12-01)

Saved searches (former Plan 6.1, T010/T027) are deferred to Phase 7 by the
user's decision. No persistence mechanism was approved or implemented.
Phase 6 now validates delivery of the currently supported feature scope.

| Check | Result | Exit code | Evidence / boundary |
|---|---|---|---|
| `.venv/bin/python -m pytest -q` | PASS | 0 | 155 passed, zero failed/skipped; includes local HTTP receiver stubs and authenticated HA test WebSockets |
| `node --test tests/frontend/*.test.cjs` | PASS | 0 | 40 passed, zero failed/skipped |
| Local package preflight | PASS | 0 | JSON parses; manifest domain/config flow/local-polling and HACS content layout agree; in-memory `git archive HEAD` includes matching integration, frontend, translation, license and HACS assets |
| Python compilation and four frontend module syntax checks | PASS | 0 | Existing Python and Node tools; no dependency installation or build system added |
| Current real-HA desktop/mobile E2E | UNVERIFIED | n/a | No authenticated target HA browser session was available; shared page was blank |
| HA 2026.11.3 compatibility | UNVERIFIED | n/a | User-reported target, not the local test runtime |
| Fresh HACS installation / repeat current-package update | UNVERIFIED | n/a | Requires the target HA/HACS instance; older user-reported updates remain historical evidence |
| Official HACS validation | UNVERIFIED | n/a | No official validator run; local metadata checks are not a substitute |

Actual local environment: Python **3.13.0**, HA **2025.4.4**, pytest
**8.3.5**, pytest-homeassistant-custom-component **0.13.236**,
defusedxml **0.7.1**, Node **24.22.1**. Test logs are retained in this session
as `phase6-python.log` and `phase6-frontend.log`.

No receiver mutation, deployment, release publication or live HA configuration
change was made. Existing simulated-browser evidence above/below is retained
as component evidence, not relabeled as target-HA E2E. The README now documents
restart/cache behavior, Sections sizing, update/rollback and release limits.

**Verdict: local checks PASS; overall NEEDS SIGNOFF.** T024 delivery
documentation is complete; T023 remains open for its external acceptance
checks. Deferred saved searches are not a release blocker for this scoped
feature set, but the missing HA/HACS acceptance checks still are.

## Sections sizing update (2026-12-01)

- Added the native card sizing API: `columns: "full"`, `rows: "auto"`.
  The card fills its containing section, including multi-column sections.
  The section's own width remains controlled by dashboard configuration.
- Frontend regression suite: **40 passed, zero failed/skipped**, exit 0.
  Module syntax, changed-file whitespace and the new Sections YAML example pass.
- Integrated Playwright exercised the packaged card in a **synthetic section
  grid**, not a running Home Assistant dashboard. At viewport widths
  320/768/1280, card and section widths matched at 288/736/1248 pixels without
  horizontal overflow. Opening a synthetic detail body grew the card by
  300 pixels; closing it restored the previous height at every tested width.
- The wide-grid regression was reproduced: fixed 12-column allocation used
  306 pixels of the 1248-pixel section; full-column allocation restored 1248.
  No receiver requests were made. The temporary server was stopped.
- Real-HA Sections acceptance remains open. Existing saved numeric
  `grid_options` can override card defaults; the documented example explicitly
  sets full width and automatic height and widens the parent section.

## Interface refinement update (2026-12-01)

- Canonical suites: **155 Python tests** and **40 frontend tests**, both exit
  0, zero failures or skips. Static-resource tests serve the new layout module;
  syntax and changed-code whitespace checks pass.
- The packaged card now has four mutually exclusive main panels, EPG
  search/program subviews, compact summaries with expandable descriptions and
  secondary actions, and a capability-gated native manual timer dialog.
  All existing server authorization, capability options and confirmation
  contracts are unchanged.
- New card tests exercise retained view input/results, roving tab focus,
  dialog cancellation/draft retention, selected-weekday disclosure, unavailable
  creation controls, validation failure keeping the dialog open, successful
  creation closing it and action feedback remaining visible across tabs.
  Existing timer, recording and AutoTimer tests still assert actual nested
  actions rather than the previous flat DOM structure.
- Integrated Playwright used real packaged ES modules and synthetic HA replies.
  All four panels had no horizontal overflow at viewport widths **320, 375,
  768 and 1280**; visible buttons met their 44-pixel minimum height. A
  **350-pixel card inside a desktop viewport** also used two-column navigation
  without overflow. Expanded timer editors and AutoTimer creation/edit forms
  were checked at 320 pixels without horizontal overflow.
- Browser journeys verified one visible main panel; retained EPG input/results;
  tab Home/End/arrow navigation; collapsed recording actions becoming available
  on expansion; native modal focus wrapping (Shift+Tab/Tab), explicit Escape
  cancellation, focus return and draft retention. A synthetic validation error
  retained the dialog and input; a later confirmed successful create closed
  it, refreshed the list and left action feedback visible after switching tabs.
- Read-only/stale synthetic replies hid manual creation and timer/recording
  mutations while preserving the connection warning. Receiver-provided
  HTML-like titles/descriptions remained text.
- No receiver API write or dependency installation was performed. The
  temporary local asset server was stopped after validation.

**Verdict: scoped UI implementation PASS; real-HA E2E NEEDS SIGNOFF.**
These browser checks do not establish the final dashboard's theme, installation
or target-HA behavior. Restart Home Assistant after updating the integration
to register the new layout asset, then hard-refresh the dashboard.

## Phase 5 update (2026-12-01)

- Full suites: `.venv/bin/python -m pytest -q` — **155 passed**, exit 0;
  `node --test tests/frontend/*.test.cjs` — **37 passed**, exit 0.
  Neither suite skipped tests.
- Python compilation and packaged JavaScript syntax checks passed.
- New tests cover completed deletion and ordered running stop/delete through
  authenticated Home Assistant WebSockets and local HTTP receiver stubs.
  They verify independent default-off options, non-admin denial, confirmation,
  stale data/identities, duplicate paths, registered folders, recurrence
  protection, ambiguous filenames, stop timeouts, an unverified stop,
  successful responses with retained recordings, partial errors and retry
  guards. Existing timer, folder and AutoTimer behavior remains green.
- Separately approved real receiver probes created exactly two new bounded
  disposable recordings. Completed deletion and running stop/verify/delete
  succeeded. Source-directory inventories confirmed removal of the observed
  media and sidecars; checked conventional trash locations contained no test
  files. Original movie reference set unchanged, zero timers remaining.
  See [receiver evidence](device-acceptance.md#phase-5-evidence-2026-12-01).
- Integrated Playwright checked the actual packaged modules with synthetic HA
  replies: cancellation caused no write; confirmed completed/running actions
  refreshed the list; German stopped-but-delete-failed feedback remained
  visible and action buttons disappeared. Viewports 375 and 1280 pixels had
  no horizontal overflow. The temporary server returned HTTP 200 for the
  harness and real module and was stopped afterward.
- Environment: Python 3.13 / HA 2025.4.4 test harness, Node 24.22.1,
  integrated Playwright available. Docker CLI exists but `docker info`
  failed; the planned in-process HTTP receiver stubs require no Docker.
  No new package, linter, build system or browser dependency was installed.
- Changed-code whitespace validation passed. Whole-worktree `git diff --check`
  reports pre-existing trailing whitespace in user-edited `AGENTS.md`, which
  was preserved.

**Verdict: implementation and scoped receiver probes PASS; overall
NEEDS SIGNOFF.** Browser results are component evidence, not actual HA
dashboard-to-receiver E2E. No real-HA session was available for that journey;
HA 2026.11.3 compatibility, fresh HACS installation and release-wide acceptance
remain open. Trash recovery, split recordings and other image configurations
are not established by these probes.

## Phase 4 update (2026-12-01)

- Full suites: 144 Python and 35 frontend tests passed, zero failures.
- Python compilation and JavaScript syntax checks passed.
- Config-entry tests verify serving the new AutoTimer panel module.
- Local HTTP receiver stubs and authenticated HA WebSocket tests cover
  recording roots/bookmarks, opaque identifiers, folder mismatch, filters,
  sorting and pagination, plus AutoTimer discovery, opt-in, admin permissions,
  stale identities, field preservation, unsupported settings and uncertain
  writes. XML DTD/entity declarations are rejected using `defusedxml`.
- The implemented read-only receiver client successfully queried both
  configured roots and parsed the AutoTimer rules/settings.
- Separately approved isolated disabled-rule receiver probes verified
  creation, narrow name/match editing and deletion/cleanup. No active rule
  was modified or activated, and no parsing/scan endpoint was invoked.
- Integrated-browser checks exercised the packaged modules with simulated
  HA data, recording filters and confirmed disabled-rule edits. At 375 and
  1280 pixels there was no horizontal overflow; HTML-like recording titles
  did not create DOM elements.
- The actual HA dashboard-to-receiver flow, active-rule management,
  activation and automatic scans remain unverified/unavailable. This update
  does not claim release-wide or Phase 6 acceptance.

The following sections retain earlier validation history and their original
counts; they are not the current suite totals.

**Date:** 2026-11-30  
**Scope:** Vu+ Manager integration and dashboard card, including the opt-in
EPG timer creation implementation, TV EPG browsing and read-only timer list.

## Verdict

**NEEDS SIGNOFF** — automated tests passed, but this is not a
complete Phase 6 acceptance. Receiver API contracts, automated tests on Home
Assistant 2026.11.3, a fresh HACS installation, the official HACS validator,
and end-to-end integration timer writes remain unverified. The browser checks below used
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
| Python tests | PASS, exit 0 | `.venv/bin/python -m pytest -q`: 69 passed, 0 failed, 0 skipped. |
| JavaScript tests | PASS, exit 0 | `node --test tests/frontend/*.test.cjs`: 15 passed, 0 failed, 0 skipped. |
| Browser checks | PARTIAL | Integrated Playwright browser, desktop 1280×800 and mobile 375×800; local card assets and simulated WebSocket results. No standalone test-runner exit code. |
| Package checks | PARTIAL | Python syntax, JSON parsing, required runtime files, JavaScript syntax, and `git diff --check` passed. No official HACS validator run. |
| HACS update | USER-REPORTED PASS | The user reports a successful update through the configured custom repository; fresh installation and official validation remain unverified. |
| Receiver and target HA | PARTIAL, user-reported | Read-only checks on HA 2026.11.3 and one direct Bruno timer create/delete on the receiver; integration-level timer writes and mobile dashboard remain unverified. No independent device requests or writes were performed; see [device acceptance](device-acceptance.md). |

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
- EPG timer creation is tested with mocked receiver responses, a local
  OpenWebif HTTP stub and authenticated Home Assistant WebSocket clients,
  including authorization, opt-in, duplicates, uncertain writes, and
  concurrent requests. This is not a real receiver acceptance test.
- The timer-list WebSocket and card have automated snapshot, pagination,
  freshness, malformed-data and path-exclusion checks. The new card view has
  not been checked in the user's Home Assistant instance.
- The new TV browsing card was exercised with simulated WebSocket data in an
  integrated browser; a 375-pixel viewport showed no horizontal overflow.
  The user independently provided receiver responses for TV service and
  two-hour EPG windows; actual HA dashboard browsing remains unverified.
- Local EPG text filtering and expandable long descriptions were exercised
  with simulated data at 375 pixels. A supplied read-only 48-hour EPG response
  has matching bouquet services. The user reports HTTP 200 and a passed
  Bruno assertion against the exact two-hour window.
- Bruno requests for isolated manual timer operations were prepared after the
  user's approval. Guard scripts were tested offline. The user reports HTTP
  200 and supplied `result: true` for manual creation; a refreshed timer list
  confirms the expected identity, interval and disabled state. A subsequent
  name edit reported HTTP 200 and `result: true`, and a refreshed list
  confirms the new name, unchanged service and interval, and disabled state. Toggle responses and
  timer lists then show it enabled and disabled again; both were reported as
  HTTP 200. Deletion was also reported as HTTP 200 with `result: true`, and a
  refreshed list confirms cleanup. A separate recurring timer create reported
  HTTP 200 and `result: true`; the refreshed list confirms `repeated: 1` and
  disabled state. Its deletion was reported as HTTP 200 with `result: true` and
  cleanup is confirmed. Weekday semantics remain unverified.
- The new opt-in manual timer WebSocket and card are covered by automated
  tests, including a local OpenWebif HTTP stub. Their real Home Assistant to
  receiver workflow has not yet been device-tested.
- A simulated browser check shows the new controls at a 375-pixel viewport
  without horizontal overflow and hides them when management is unavailable.
- Browser checks cover connected status, EPG search, timer status, recording
  rendering without HTML injection, German language, stale/empty states, and
  mobile width. They do not prove Home Assistant dashboard registration or
  device compatibility.
- The HACS command-line validator is not installed. No independent HACS
  fresh-installation, release, update, or publication check was performed
  during automated validation. Static checks do not replace HACS validation;
  the successful update was reported separately by the user.

## Uncovered acceptance journeys

Timer editing and repeating timer management, recording deletion or stopping,
and AutoTimer rule management cannot be tested because they are not implemented.
The original plan's write, confirmation, permission, and persistence journeys
therefore remain open rather than passing by default. Independent end-to-end
testing against the actual receiver and intended HA version requires access
and explicit approval; no production data may be modified.

The user also reports that EPG result titles in the card cannot be selected
in desktop Safari and that manual dashboard JavaScript registration is
cumbersome. These usability issues remain open; the selection issue has not
been independently reproduced or diagnosed.

The user reports personally creating, checking and removing an isolated test
timer. In a separate Bruno test, create and delete returned HTTP 200 and
`result: true`; the supplied post-create list matched the EPG event with
margins, and the user confirmed its absence from the final list. Conflict
behavior and the opt-in integration action remain unverified on the device.

User-supplied read-only JSON responses were subsequently checked locally.
Existing parsers accepted all supplied EPG events and recordings and the
empty timer list. A populated timer response was subsequently supplied.
These files contain private data and are not test fixtures for committing.
