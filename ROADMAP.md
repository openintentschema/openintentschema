# Roadmap

What is published, what comes next, and what is open before version 1.0 and before the transfer
to a foundation. The open questions of the specification itself are in its Appendix C; this file
adds the work around them. It is updated whenever an item is done, added or dropped.

Last updated: 2026-12-30.

## Published

- Specification v0.3 (working draft 7), with its schema, fixtures and the profiles
  `regulated/v0.3` and `autonomy/v0.2`. Versions 0.1 and 0.2 stay published and frozen.
- Reference tools: `ois-tools` for Python (PyPI, container image) and the validator for Node.js
  (npm). Their changelogs list the releases.
- Guides in English and German on [openintentschema.io](https://openintentschema.io).

## Next: the tools follow version 0.3

Version 0.3 carries the RFCs
[#17](https://github.com/openintentschema/openintentschema/issues/17) to
[#20](https://github.com/openintentschema/openintentschema/issues/20): withdrawing a delegation,
evidence for a reworded criterion, the normative reference method with a check of declared values,
and events that stay informative. The released tools follow version 0.2. To do, in this order
([specification/README.md](specification/README.md)):

- Record the keyless signed fixture again on `main`; until then two fixtures are left out and
  `fixtures/generate.py --check` fails.
- `ois-tools`, then `tools-js`: the new gate in R18, carry-over through `restates` in R4 and in the
  coverage, R20, R21, the `subject` of a measurement, the new profile versions, and the coverage
  values of the fixture manifest as a test of the computation.
- The guides, English and German, from runs of those releases.

## Before 1.0

From 1.0, minor versions only add optional fields, so these have to be settled first.

**Open questions (Appendix C):**

- Proof of derivation: how a producer shows that a test's `context` is complete.
- Runtime attestation: how a runtime proves that it recorded a context faithfully.

**Practice:**

- A second design partner round on version 0.3: several intents per run, delegation and its
  withdrawal, reworded criteria, models as actors, declared coverage.
- Level 3 in real pipelines: signed passports are little tried. First step, once the
  tools follow version 0.3: they record their own releases and publish a signed Quality Passport
  with each. Proposed start: one intent for the validator with a criterion per integrity rule, the
  conformance tests as evidence, the intent approved by a maintainer, and the passport signed
  keyless in the release workflow.
  - To build in the tools repository, which holds no OIS records today: the intent and the actors
    for the maintainer, the pipeline and the test suite; a JUnit report from the test run, which
    the release workflow does not have; a way for a conformance test to name its rule as the key
    of a criterion; and the steps that record the evidence, write the release decision, build,
    sign and publish the passport.
  - To decide first: (1) the tests and the code come from the same actor, so R5 allows no
    `derivedFrom: intent` and the reference method gives an intent coverage of 0: accept that, or
    have the tests derived from the intent by another actor; (2) who makes the release decision
    R16 asks for, the pipeline as a tool or a maintainer for each release; (3) where the passport
    is published, for example with a GitHub release, which the tools repository does not create
    so far; (4) the pseudonymous actor of the maintainer who approves the intent with
    `ois intent approve`.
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
