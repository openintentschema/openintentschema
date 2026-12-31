# Roadmap

What is published, what comes next, and what is open before version 1.0 and before the transfer
to a foundation. The open questions of the specification itself are in its Appendix C; this file
adds the work around them. It is updated whenever an item is done, added or dropped.

Last updated: 2026-12-31.

## Published

- Specification v0.3 (working draft 7), with its schema, fixtures and the profiles
  `regulated/v0.3` and `autonomy/v0.2`. Versions 0.1 and 0.2 stay published and frozen.
- Reference tools: `ois-tools` for Python (PyPI, container image) and the validator for Node.js
  (npm), both for version 0.3 since `ois-tools` 0.19 on PyPI and 0.6 on npm. Their changelogs list
  the releases. Each release of both packages carries a signed Quality Passport.
- Guides in English and German on [openintentschema.io](https://openintentschema.io).

## Before 1.0

From 1.0, minor versions only add optional fields, so these have to be settled first.

**Open questions (Appendix C):**

- Proof of derivation: how a producer shows that a test's `context` is complete.
- Runtime attestation: how a runtime proves that it recorded a context faithfully.
- The code behind a build: [RFC #23](https://github.com/openintentschema/openintentschema/issues/23),
  open for comment until 14 January 2027 at least. It changes R5, R14 and the diverse variant of
  Appendix D, and is planned for version 0.4, with what the design partner round brings by then.

**Practice:**

- A second design partner round on version 0.3: several intents per run, delegation and its
  withdrawal, reworded criteria, models as actors, declared coverage.
- Level 3 in real pipelines: signed passports are little tried outside of this project, whose two
  packages publish one with each release. Next: tests written from the intent by an actor who does
  not know the code, because the coverage of those passports is 0 as long as one agent writes code
  and tests.
- An intent of the tools is approved by merging its pull request since `ois-tools` 0.20. The next
  version of the intent will be the first one approved that way.
- The GitLab CI template of the tools is checked for its form only; run it on a GitLab instance.

**Formal:**

- IANA registration of the media type `application/vnd.ois+json`; a possible URN namespace.
- The status of the profiles: `regulated` is an example, `autonomy` a draft.
- Rulesets on GitHub for the three repositories ([MAINTAINERS.md](MAINTAINERS.md)).

## Before the transfer to a foundation

[GOVERNANCE.md](GOVERNANCE.md) names the moment: version 1.0 or three independent
implementations, whichever comes first.

- A patent commitment for the specification text and the schema (Appendix C, IPR policy).
- A trademark check and registration of the name; "Open Intent Schema" is a working title.
- Editors and implementations from more than one organization.
- The choice of the foundation and its conditions for admission.

## Parked

Not planned until someone needs it:

- `ois measure` for several intents in one run.
- An action in the GitHub Marketplace; the setup action in the tools repository does the work.
- German versions of the specification, reference and community pages.
- An implementation for the JVM.
