# Releasing Vu+ Manager

HACS installs this integration from a **published GitHub release**. Preparing a
draft is deliberately separate from publishing it. Neither pushes, pull
requests nor the manual preparation workflow publish an update.

## One-time repository setup

- Enable GitHub Actions and allow the pinned official actions used by the
  workflows. Repository/organization policy must permit `contents: write` for
  the draft job. No personal access token or repository secret is required.
- The official HACS action requires a **public** repository. Configure an
  accurate repository description, relevant topics, an enabled issue tracker
  and a license in the GitHub repository settings. Suggested description:
  **"Home Assistant integration for managing Vu+ receiver EPG, timers,
  recordings and AutoTimer through OpenWebif."** Suggested topics:
  `home-assistant`, `home-assistant-integration`, `vuplus`, `enigma2`,
  `openwebif`. GitHub repository description/topics are not configured by
  files in this repository. Do not ignore failed HACS checks to obtain a green
  run.
- Consider protecting `main` with the three validation checks: **Python,
  frontend and package**, **Hassfest**, and **HACS**.
- Keep published release tags immutable. A tag ruleset preventing tag updates
  and deletion is recommended. Do not delete old releases needed for rollback.
- Dependabot proposes weekly GitHub Actions updates. Review these as normal
  pull requests, including their validation results.

## What is automated

[Validate](../.github/workflows/validate.yml) runs on pull requests targeting
`main`, pushes to `main`, and manual dispatch. The release workflow reuses the
same checks:

1. Validate the integration version, packaged JSON, required runtime files,
   local brand icon and bundled static JavaScript imports.
2. Install [the pinned test baseline](../requirements-test.txt) and run the
   Python suite with Python 3.13 and the Node suite with Node 24.
3. Check Python and shipped JavaScript syntax.
4. Run official Hassfest and HACS validation, without ignored checks.
   `REPOSITORY_REF` explicitly selects the workflow commit for HACS; checkout
   also selects that SHA, including the merge commit for pull-request checks.

The test plugin pins Home Assistant **2025.4.4**, pytest and its HA fixture
plugins. This is a fixed test baseline, not a complete transitive dependency
lockfile or proof of compatibility with every later HA release.
[hacs.json](../hacs.json) declares **2025.4.4** as the minimum supported/tested
baseline; older versions are not certified. The reported target HA 2026.11.3
still needs its own runtime acceptance.

Action references are pinned to full commit SHAs. The official HACS and
Hassfest actions use upstream rolling container images, so their rules can
change independently of this repository. A newly failing validator must be
investigated, not silently disabled.

All runtime files, including the original local brand icon and frontend
modules, live inside `custom_components/vuplus_manager/`. HACS uses normal
source-based delivery. There is **no custom release ZIP**, npm dependency
installation or frontend build step.

## Prepare a release

1. Choose a version and change **only the intended release metadata/code**
   in a normal reviewed commit or pull request. The integration manifest
   version and intended release tag must match exactly, with **no `v` prefix**:
   - Stable: `0.1.0`
   - Alpha/beta/release candidate: `0.1.0a1`, `0.1.0b1`, `0.1.0rc1`
2. Initial releases should be **prereleases** while real HA/HACS acceptance
   remains incomplete. This automation change intentionally leaves the
   manifest at `0.1.0`; prepare a separate version change to `0.1.0b1` before
   the first beta. Do not merely mark a stable-version tag as beta.
3. Merge into `main` and review all validation results. Do not pre-create
   the release tag or another draft for that version.
4. Open **Actions > Prepare release draft > Run workflow**, select **main**,
   and enter the exact manifest version.
5. The workflow revalidates that commit, verifies `main` has not advanced,
   refuses existing tags or releases (including drafts), and creates a
   **draft only**, targeted at the exact tested commit.
   Alpha/beta/RC suffixes determine the prerelease flag automatically.
   It neither edits `main` nor moves or deletes any tag.
6. Follow **Open release draft** in the workflow summary. Review the
   generated change notes and replace the maintainer checklist with actual
   installation instructions, tested versions, user-visible changes and
   known limitations. Do not publish unverified compatibility claims.

Only the final draft job receives repository write permission. Checks use
read-only permissions and checkout does not persist Git credentials.
No workflow connects to a receiver or a live Home Assistant instance.

If `main` advances, start preparation again at the new commit. If a draft
already exists, inspect it manually rather than rerunning the workflow to
overwrite it. API failures fail the job; they are not treated as "not found".
After an uncertain creation error, inspect GitHub Releases before retrying.

## Publish manually

Before pressing **Publish release**, verify:

- The draft version, prerelease flag and target commit are correct.
- All three automated checks passed for that commit.
- The release notes state the actual acceptance scope and known limitations.
- Fresh HACS installation, update, HA restart and browser-cache reload have
  been tested on the intended HA/HACS versions.
- The applicable desktop/mobile dashboard and separately approved receiver
  journeys have been recorded in [device acceptance](device-acceptance.md).

Workflow success alone does **not** close these runtime acceptance gates.
Current boundaries are in [the validation report](runtime-validation-report.md).
Publish an explicitly scoped beta while required production checks remain
open; do not describe it as a stable, fully accepted release.

Publishing is always a human action in GitHub Releases. Do not change the
validated target commit or version in the draft. Prereleases are opt-in for
HACS users; users must enable beta versions for this repository to select them.
For a stable release, prepare and validate a **new stable-version commit/tag**.
Choose whether it should be the latest release when publishing; the draft
workflow never promotes a release to latest automatically.

No manually attached ZIP is needed. A tag without a published release is not
the release process; before the first published release HACS may use the
default branch instead.

## Updating and rollback

After updating through HACS, restart Home Assistant and reload the dashboard.
If necessary, clear the browser cache or refresh the card resource URL's
version parameter. Integration and frontend assets must come from the same
release.

Keep a Home Assistant backup. To roll back, select an older published version
in HACS, restart HA and reload the frontend cache. Preserve old releases and
tags; never replace the contents of an already published version.

## Local preflight

From the repository root, with Python 3.13 and Node 24:

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
node --test tests/frontend/*.test.cjs
.venv/bin/python -m scripts.validate_release --version 0.1.0
```

Replace the last version with the intended manifest version. The helper is
read-only and emits `version=...` and `prerelease=true|false`; it does not
create a tag, release or receiver action.

Official HACS/Hassfest checks require their GitHub/container environment.
Local preflight is not a substitute for their successful GitHub runs.

## References

- [HACS integration requirements](https://hacs.xyz/docs/publish/integration/)
- [Official HACS validation action](https://hacs.xyz/docs/publish/action/)
- [Home Assistant marketplace release guidance](https://contributors.home-assistant.io/marketplace/guides/releases/)
