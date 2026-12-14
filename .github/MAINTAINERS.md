# Maintainer Guide

Use the [triage guide](ISSUE_TRIAGE.md) to categorize reports and the [security policy](../SECURITY.md) for private reports.

## Triage Policy

Apply these labels during triage.

- One `type:*` label.
- One or more `area:*` labels.
- One `priority:*` label when impact is clear.
- One `difficulty:*` label for contributor-ready work.
- One `size:*` label for estimated PR scope.
- One workflow label such as `status:needs-triage`, `status:ready`, `status:claimed`, or `status:blocked`.

Review the [contribution guide](../CONTRIBUTING.md) for setup and test commands.

## Assignment Policy

- Assign one contributor per issue unless the task is explicitly collaborative.
- Prefer contributors who explain how they will approach the issue.
- If a contributor is inactive for several days, ask for a status update before reassigning.

## Review Standards

Review the following before merging.

- The PR links the issue.
- Tests cover the changed behavior.
- Public API changes include docs or examples.
- Error messages are useful to users.
- Published examples work with the latest stable version.
- CI passes on supported Python versions.
- The PR title follows Conventional Commits.
- Labels match the [repository label list](labels.yml).

## Release Notes

Summarize changes in one sentence under the appropriate category.

- User-visible feature.
- Bug fix.
- Performance improvement.
- Packaging or CI reliability change.
- Documentation improvement that materially helps adoption.

Avoid merging unrelated changes into one PR because it makes release notes and regressions harder to understand.

## Release and publishing

Merging to `main` runs tests, builds the distributions and updates the website.
A merge does not publish packages or create a release tag.

1. Use the CI workflow for a dry run. Both distribution jobs build a wheel from the source archive, check package contents and test the installed wheel away from the checkout. Both archives must include the [Apache license](../LICENSE) and [original MIT notice](../NOTICE.txt). The package expression `Apache-2.0 AND MIT` records the obligations for the combined distribution.
2. When preparing a release, manually run **Prepare release pull request** from main or review a version and changelog change directly. Confirm a stable V2 version in `pyproject.toml` before tagging.
3. After the release commit passes CI, a maintainer can tag that exact main commit as `v2.X.Y`. Keep the release manifest in sync with the last stable version.
4. Manually run [the tagged release workflow](workflows/build_wheels.yml) on main with the existing tag. Leave publishing unchecked for a verification run. The tag must identify the current main commit and match the package metadata.
5. For an approved publication, repeat the verified run with publishing explicitly checked. Only that job uses the `pypi` environment and the repository's configured trusted publisher. Check the public artifacts before updating the install instructions.

The [native V1 snapshot](https://github.com/im-anishraj/arnio/tree/legacy/native-v1) preserves the earlier build and release documentation.
