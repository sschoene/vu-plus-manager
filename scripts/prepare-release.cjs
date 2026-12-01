/** Create a new draft at the validated main commit, never publish or replace a tag. */
module.exports = async function prepareRelease({ github, context, version, prerelease }) {
  const match = /^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:(a|b|rc)(0|[1-9][0-9]*))?$/.exec(version);
  if (
    context.ref !== "refs/heads/main"
    || !/^[a-f0-9]{40}$/.test(context.sha)
    || !match || match[0] !== version
    || prerelease !== Boolean(match[4])
  ) {
    throw new Error("Release requires main, an exact commit SHA and valid release version metadata.");
  }
  const repository = context.repo;
  let existingTag;
  try {
    existingTag = await github.rest.git.getRef({ ...repository, ref: `tags/${version}` });
  } catch (error) {
    if (error.status !== 404) throw error;
  }
  if (existingTag) throw new Error(`The tag already exists: ${version}. Never move release tags.`);

  for (let page = 1; ; page += 1) {
    const { data: releases } = await github.rest.repos.listReleases({
      ...repository, per_page: 100, page,
    });
    if (releases.some((release) => release.tag_name === version)) {
      throw new Error(`A release already exists: ${version}. Review it manually instead of overwriting it.`);
    }
    if (releases.length < 100) break;
  }
  const { data: main } = await github.rest.git.getRef({ ...repository, ref: "heads/main" });
  if (main.object.sha !== context.sha) {
    throw new Error("main has moved since validation. Run this workflow again on the current main commit.");
  }

  const { data: release } = await github.rest.repos.createRelease({
    ...repository,
    tag_name: version,
    target_commitish: context.sha,
    name: version,
    draft: true,
    prerelease,
    make_latest: "false",
    generate_release_notes: true,
    body: [
      "## Maintainer checklist before publishing",
      "- Review the generated changes and describe user-visible fixes and known limitations.",
      "- Record the tested Home Assistant/HACS versions and installation/update results.",
      "- Keep initial releases as prereleases until the outstanding acceptance checks pass.",
      "- Review docs/releasing.md; workflow success is not real-device acceptance.",
      "",
      "## Updating",
      "Update through HACS, restart Home Assistant and reload the dashboard/browser cache.",
      "Keep a Home Assistant backup and use a previous published version for rollback.",
    ].join("\n"),
  });
  return release;
};
