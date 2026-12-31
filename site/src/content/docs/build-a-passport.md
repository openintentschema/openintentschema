---
title: Build a Quality Passport
description: Collect the records behind a release into a Quality Passport and check it.
---

A Quality Passport collects the intents, evidence, decisions and findings behind a release, so
that an auditor, a customer or a regulator can verify it without access to your tools
([specification section 8](/specification/quality-passport/)). `ois passport`, part of the
[`ois-tools`](/develop/tools/) package, assembles one from the records
you already have. The commands assume `ois` is installed and `OIS_NAMESPACE` is set
([Getting started](/getting-started/#next-steps)).

## What goes in

- **The approved intents** with their approval decisions, for example written with
  [`ois intent`](/approve-intents/).
- **Evidence** and the test and code artifacts it points to, for example from
  [`ois junit`](/getting-started/) or from tests derived from the intents.
- **The build artifact** being released, with its digest, and **the actors** every record names:
  who approved, who built, who decides the release and who issues the passport.
  [`ois record`](/record/) writes them; record the build right after building it, before the
  tests run ([Link tests to criteria](/link-tests/#2-record-the-build-before-the-tests-run)):

  ```bash
  DEV=$(ois record actor --kind human --name dev-3a8e)
  COMMIT=$(ois record artifact --commit . --kind code --produced-by "$DEV")
  CI=$(ois record actor --kind tool --name "CI build" --version 7)
  BUILD=$(ois record artifact dist/billing-2026.10.4-py3-none-any.whl --kind build \
    --location pkg:pypi/billing@2026.10.4 --produced-by "$CI" --input "$COMMIT")
  RM=$(ois record actor --kind human --name release-manager-1d2e)
  ISSUER=$(ois record actor --kind tool --name "Passport issuer" --version 1)
  ```

- **Open findings** for the listed intents, so the passport does not hide known defects, and the
  decisions that resolved earlier ones (`ois record finding`, `supersede` and `decision`).

A passport must be self-contained: every reference in it resolves to a record inside it (rule R10).

## Build it

```bash
ois passport build .ois/ --release-name billing --release-version 2026.10.4 \
  --build "$BUILD" --issuer "$ISSUER" --approve-release-by "$RM" --output passport.json
```

- **Inputs** are record or bundle files, or whole directories such as `.ois/`, in JSON or YAML;
  add the bundles or `.ois/` folders your test jobs handed on as artifacts.
  The same record in several inputs is kept once. Two different records with the same id are
  refused.
- **Intents:** each intent is listed in its latest approved version, as rule R15 recommends. Name
  them with `--intent` to choose, and narrow the criteria with `--scope`.
- **Release decision:** `--approve-release-by` records who approved the release, bound to the
  build's digest (rule R16). Leave it out if your release gate already recorded the decision, for
  example with `ois record decision --gate release`: `ois passport build` refuses to add a second
  approval for the same build.
- **Subject:** the statement's subject is the build artifact and its digest, which is what a
  consumer compares with the artifact they received. A release of several parts lists each of
  them ([below](#a-release-of-several-parts)).
- **Coverage:** the passport reports intent coverage by the
  [reference method](/methods/basic-intent-coverage/v0.3/) in `assessments`, with `--per-intent`
  also for each listed intent on its own. Leave it out with `--no-coverage` if you report your own
  method.

`ois passport` validates the passport before writing it. If it would break a rule, it names the
rule and writes nothing. Warnings, such as self-declared contexts (R12) or open high findings
(R13), are shown and the passport is written.

### A release of several parts

A release often ships more than one thing, for example two container images. Record each part,
and the release as a build that lists them as `--input`:

```bash
API=$(ois record artifact --digest sha256:4f3c2b1a… --location pkg:oci/billing-api \
  --kind build --produced-by "$CI" --input "$COMMIT")
WEB=$(ois record artifact --digest sha256:9a8b7c6d… --location pkg:oci/billing-web \
  --kind build --produced-by "$CI" --input "$COMMIT")
RELEASE=$(ois record artifact dist/release.json --kind build \
  --location pkg:generic/billing@2026.10.4 --produced-by "$CI" --input "$API" --input "$WEB")

ois passport build .ois/ --release-name billing --release-version 2026.10.4 \
  --build "$RELEASE" --issuer "$ISSUER" --approve-release-by "$RM" \
  --subject "billing-api=$API" --subject "billing-web=$WEB" --output passport.json
```

The statement then names both parts, each with the digest a consumer can compare:

```json
"subject": [
  { "name": "billing-api", "digest": { "sha256": "4f3c2b1a…" } },
  { "name": "billing-web", "digest": { "sha256": "9a8b7c6d…" } }
]
```

One release decision covers every subject: each is the released build or one of its inputs (rule
R16). Without `NAME=`, a subject is named by its artifact's location. Anything else is refused:

```
ois passport: the subject https://ois.acme.example/artifacts/billing-2026-10-4-py3-none-any-whl-1f148121b804 is neither the build https://ois.acme.example/artifacts/release-json-81ffa6561230 nor one of its inputs, so the release decision does not cover it (R16)
```

## Check it

Anyone can check a passport with the validator, and recompute the coverage it declares:

```bash
ois validate passport.json
ois coverage passport.json
```

For the worked example of the specification:

```
https://ois.acme.example/intents/INT-142@1#AC-1  not covered
    no evidence
https://ois.acme.example/intents/INT-142@1#AC-2  covered  https://ois.acme.example/evidence/EV-9021
intentCoverage 0.5 (declared 0.5)
intentCoverageAttested 0.0
intentCoverageWeighted 0.5
intentCoverageDiverse 0.5
```

`ois coverage` shows per criterion which evidence counts and why the rest does not. Evidence for
a criterion with a target counts only when it meets the target under its conditions
([Measure non-functional criteria](/measure/#4-state-the-conditions-of-a-target)). Before the passport exists,
`ois coverage .ois/ --build "$BUILD"` shows what is still missing.

Both commands compare the declared values with the computed ones (rule R21) and exit with 1 if one
does not agree. Had the example declared 0.9:

```
passport.json: violation [R21] $.predicate.assessments[0].value: declared intentCoverage 0.9, computed 0.5
```

A declared value agrees if it is within half a unit of its last decimal place, counted as two
places at least: for one third, 0.33 and 0.3333 agree, 0.3 does not. `intentCoverageAttested` is
compared only in a passport whose signatures are all verified; otherwise the validator reports as
info that it did not check the value.

`--format markdown` writes the same as tables, for a CI job summary or a pull request comment.
On GitHub:

```yaml
- run: ois coverage .ois/ --build "$BUILD" --format markdown >> "$GITHUB_STEP_SUMMARY"
```

`intentCoverageAttested` counts only evidence whose test context was recorded by another actor
who signed the passport (rule R12). In an unsigned passport it is 0. `intentCoverageDiverse`
counts only evidence whose test and subject were made with different models, or where one of the
two lists no model and comes from a person.

### Stop below a minimum

`--min` makes the job fail when a measurement is below a minimum, given as a share from 0 to 1.
With `--per-intent`, the coverage of each intent is shown as well, and the minimum applies to each
intent instead of to all criteria together, so that a well covered intent does not hide another:

```bash
ois coverage .ois/ --build "$BUILD" --per-intent --min intentCoverage=0.8
```

For the records of the worked example, without a scope:

```
https://ois.acme.example/intents/INT-142@1#AC-1  not covered
    no evidence
https://ois.acme.example/intents/INT-142@1#AC-2  covered  https://ois.acme.example/evidence/EV-9021
https://ois.acme.example/intents/INT-142@1#NFR-1  not covered
    no evidence
https://ois.acme.example/intents/INT-142@1  intentCoverage 0.3333  intentCoverageAttested 0.0  intentCoverageWeighted 0.375  intentCoverageDiverse 0.3333
intentCoverage 0.3333
intentCoverageAttested 0.0
intentCoverageWeighted 0.375
intentCoverageDiverse 0.3333
ois coverage: intentCoverage 0.3333 of https://ois.acme.example/intents/INT-142@1 is below the minimum 0.8
```

The command exits with 1 and names every value below its minimum. Repeat `--min` for several
measurements, for example `--min intentCoverageAttested=0.5`. It only checks: who approved the
release is still recorded as a release decision.

## Sign it

Level 3 conformance requires a signed passport, and a recipient can then attribute it to its
issuer. Add `--sign issuer.key` (and the key of the runtime that recorded the contexts) to
`ois passport build`, and check the result with `ois validate passport.dsse.json --trusted-key
keys/`. In a pipeline, the passport can also be signed keylessly, for example with
`actions/attest` on GitHub. See [Sign bundles and passports](/sign/).
