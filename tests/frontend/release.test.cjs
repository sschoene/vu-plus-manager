/** Verify the draft-only release workflow with an in-memory GitHub API. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const prepareRelease = require("../../scripts/prepare-release.cjs");

/** Create an API fixture that records every attempted release mutation. */
function fixture(overrides = {}) {
  const writes = [];
  const sha = "a".repeat(40);
  const context = {
    repo: { owner: "owner", repo: "project" },
    ref: "refs/heads/main",
    sha,
  };
  const github = {
    rest: {
      git: {
        getRef: async ({ ref }) => {
          if (ref === "heads/main") return { data: { object: { sha } } };
          throw Object.assign(new Error("Not found"), { status: 404 });
        },
      },
      repos: {
        listReleases: async () => ({ data: [] }),
        createRelease: async (request) => {
          writes.push(request);
          return { data: { ...request, html_url: "https://github.com/owner/project/releases/1" } };
        },
      },
    },
  };
  return { github, context, version: "0.1.0b1", prerelease: true, writes, ...overrides };
}

test("creates only a prerelease draft at the exact tested SHA", async () => {
  const options = fixture();
  await prepareRelease(options);
  assert.equal(options.writes.length, 1);
  const request = options.writes[0];
  assert.equal(request.draft, true);
  assert.equal(request.prerelease, true);
  assert.equal(request.target_commitish, options.context.sha);
  assert.equal(request.tag_name, "0.1.0b1");
  assert.equal(request.generate_release_notes, true);
  assert.equal(request.make_latest, "false");
});

test("stable versions still create drafts, never latest/published releases", async () => {
  const options = fixture({ version: "0.1.0", prerelease: false });
  await prepareRelease(options);
  assert.equal(options.writes[0].draft, true);
  assert.equal(options.writes[0].prerelease, false);
  assert.equal(options.writes[0].make_latest, "false");
});

test("rejects non-main dispatch and invalid version metadata before API writes", async () => {
  for (const change of [
    { version: "v0.1.0" },
    { version: "0.1.0", prerelease: true },
    { context: { repo: { owner: "owner", repo: "project" }, ref: "refs/heads/feature", sha: "a".repeat(40) } },
  ]) {
    const options = fixture(change);
    await assert.rejects(prepareRelease(options));
    assert.equal(options.writes.length, 0);
  }
});

test("rejects existing tags without changing or deleting them", async () => {
  const options = fixture();
  options.github.rest.git.getRef = async () => ({ data: { object: { sha: options.context.sha } } });
  await assert.rejects(prepareRelease(options), /tag already exists/);
  assert.equal(options.writes.length, 0);
});

test("finds conflicting drafts beyond the first release page", async () => {
  const options = fixture();
  options.github.rest.repos.listReleases = async ({ page }) => ({
    data: page === 1
      ? Array.from({ length: 100 }, (_, index) => ({ tag_name: `older-${index}` }))
      : [{ tag_name: options.version, draft: true }],
  });
  await assert.rejects(prepareRelease(options), /release already exists/);
  assert.equal(options.writes.length, 0);
});

test("aborts if main moved since validation", async () => {
  const options = fixture();
  options.github.rest.git.getRef = async ({ ref }) => {
    if (ref === "heads/main") return { data: { object: { sha: "b".repeat(40) } } };
    throw Object.assign(new Error("Not found"), { status: 404 });
  };
  await assert.rejects(prepareRelease(options), /main has moved/);
  assert.equal(options.writes.length, 0);
});

test("API failures are not mistaken for absent tags or successful releases", async () => {
  for (const operation of ["tag", "list", "create"]) {
    const options = fixture();
    const failure = Object.assign(new Error("API unavailable"), { status: 403 });
    if (operation === "tag") options.github.rest.git.getRef = async () => { throw failure; };
    if (operation === "list") options.github.rest.repos.listReleases = async () => { throw failure; };
    if (operation === "create") options.github.rest.repos.createRelease = async () => { throw failure; };
    await assert.rejects(prepareRelease(options), /API unavailable/);
    assert.equal(options.writes.length, 0);
  }
});
