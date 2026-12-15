# Maintainers

| Name | Role | Organization |
| --- | --- | --- |
| Louis Stark | Editor | [Intellon](https://intellon.io) |

Editors from one organization must not form a majority once more than one organization participates.

## Before the first stable release

Decided 2026-10-28: once the first stable version goes live, set up GitHub rulesets in this
repository, in [openintentschema/tools](https://github.com/openintentschema/tools) and in
[openintentschema/tools-js](https://github.com/openintentschema/tools-js):

- block force pushes and deletions on `main`;
- require a pull request (admin bypass optional) and the CI checks;
- in the two tools repositories, a tag ruleset for `v*` that only admins may push;
- require contributors to sign off on web-based commits (covers the website's "Edit page" link);
- require approval for workflow runs from fork pull requests.

Until then `main` is unprotected.
