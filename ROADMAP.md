# Roadmap

What is published, what comes next, and what is open before version 1.0 and before the transfer
to a foundation. The open questions of the specification itself are in its Appendix C; this file
adds the work around them. It is updated whenever an item is done, added or dropped.

Last updated: 2026-12-15.

## Published

- Specification v0.2 (working draft 6), with its schema, fixtures and the profiles
  `regulated/v0.2` and `autonomy/v0.1`. Version 0.1 stays published and frozen.
- Reference tools: `ois-tools` for Python (PyPI, container image) and the validator for Node.js
  (npm). Their changelogs list the releases.
- Guides in English and German on [openintentschema.io](https://openintentschema.io).

## Next version of the specification (0.3)

RFCs in preparation; each needs an issue with the label `rfc` and 14 days for comments
([GOVERNANCE.md](GOVERNANCE.md)):

- Withdrawing a delegation before `validUntil` (gate `delegation-revocation`, R18).
- Evidence for a reworded criterion (`restates` on a criterion).
- The reference method for intent coverage becomes normative, with a rule that compares the
  declared values with the computed ones.
- Events stay informative; a binding of their own if implementations come to need one.

A change to the schema makes a new version with its own URIs, as for 0.2 (RFC #6).

## Before 1.0

From 1.0, minor versions only add optional fields, so these have to be settled first.

**Open questions (Appendix C):**

- Proof of derivation: how a producer shows that a test's `context` is complete.
- Runtime attestation: how a runtime proves that it recorded a context faithfully.
- The three RFC subjects above: delegation, evidence across versions, the reference method.

**Practice:**

- A second design partner round on version 0.2: several intents per run, delegation, models as
  actors.
- Level 3 in real pipelines: signed passports are little tried. First step: the reference tools
  record their own releases and publish a signed Quality Passport with each.
- The GitLab CI template of the tools is checked for its form only; run it on a GitLab instance.

**Formal:**

- IANA registration of the media type `application/vnd.ois+json`; a possible URN namespace.
- The status of the profiles: `regulated` is an example, `autonomy/v0.1` a draft.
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
