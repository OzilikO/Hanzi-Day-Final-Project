// release.config.js - configuration for semantic-release (same as Week 11).
// semantic-release reads the commit messages since the last release tag,
// decides the next version (MAJOR.MINOR.PATCH), writes the changelog,
// bumps the VERSION file, commits those files back and creates a git tag.
//
// HanziDay starts at 0.x: the first commit is tagged v0.0.0, so releases
// continue from there (0.1.0, 0.1.1, ...) instead of starting at 1.0.0.
// While the project is in development, do NOT use "BREAKING CHANGE" or
// "feat!:". The one commit that marks the finished project uses
// "BREAKING CHANGE: ..." and makes the 1.0.0 release.

module.exports = {
  // Only commits on the "main" branch create releases.
  branches: ["main"],

  // Tag name for each release, e.g. v1.2.3
  tagFormat: "v${version}",

  plugins: [
    // 1) ANALYZE: read commit messages and decide the release type.
    //    Uses the standard Conventional Commits rules:
    //      fix: ...              -> PATCH  (0.1.0 -> 0.1.1)
    //      feat: ...             -> MINOR  (0.1.0 -> 0.2.0)
    //      BREAKING CHANGE ...   -> MAJOR  (0.9.0 -> 1.0.0, the finished project)
    //      ci:, docs:, test:, chore:, refactor: ... -> no release
    [
      "@semantic-release/commit-analyzer",
      {
        preset: "conventionalcommits",
        // The standard parser only reads "BREAKING CHANGE:" in the commit
        // footer. This pattern also accepts it as the commit TYPE on the
        // first line, e.g. "BREAKING CHANGE: Readme file changed major."
        parserOpts: {
          headerPattern: /^(\w*(?: CHANGE)?)(?:\((.*)\))?!?: (.*)$/,
          noteKeywords: ["BREAKING CHANGE", "BREAKING CHANGES"],
        },
        releaseRules: [{ type: "BREAKING CHANGE", release: "major" }],
      },
    ],

    // 2) NOTES: generate the release notes text from the same commits.
    [
      "@semantic-release/release-notes-generator",
      {
        preset: "conventionalcommits",
        parserOpts: {
          headerPattern: /^(\w*(?: CHANGE)?)(?:\((.*)\))?!?: (.*)$/,
          noteKeywords: ["BREAKING CHANGE", "BREAKING CHANGES"],
        },
        // Section headings in the changelog for each commit type.
        presetConfig: {
          types: [
            { type: "BREAKING CHANGE", section: "Breaking Changes" },
            { type: "feat", section: "Features" },
            { type: "fix", section: "Bug Fixes" },
          ],
        },
      },
    ],

    // 3) CHANGELOG: prepend the release notes to CHANGELOG.md.
    [
      "@semantic-release/changelog",
      {
        changelogFile: "CHANGELOG.md",
        changelogTitle: "# Changelog",
      },
    ],

    // 4) EXEC: in the "prepare" step (after the new version is known),
    //    run our Python script to write the version into the VERSION file.
    [
      "@semantic-release/exec",
      {
        prepareCmd: "python publish/bump_version.py ${nextRelease.version}",
      },
    ],

    // 5) GIT: commit the updated CHANGELOG.md and VERSION back to the repo.
    //    "[skip ci]" stops this commit from starting the pipeline again
    //    (otherwise it would loop forever).
    [
      "@semantic-release/git",
      {
        assets: ["CHANGELOG.md", "VERSION"],
        message:
          "chore(release): ${nextRelease.version} [skip ci]\n\n${nextRelease.notes}",
      },
    ],

    // 6) GITHUB: create a GitHub Release page for the new tag.
    "@semantic-release/github",
  ],
};
