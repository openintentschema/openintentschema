---
title: Record artifacts, decisions and findings
description: Write the actors, artifacts, evidence, decisions and findings of a delivery with ois record, digests included.
---

Between an approved intent and a Quality Passport lie the records of the delivery itself: who
worked on it, what they produced, which tests passed, which gates were decided and which defects
turned up. `ois record`, part of the [`ois-tools`](/develop/tools/) package, writes each of them with one command. It computes digests, ids and timestamps, checks the
record and prints the reference other records use for it.

## Set up

```bash
pip install ois-tools              # or: uv tool install ois-tools
export OIS_NAMESPACE=https://ois.acme.example
```

Ids are derived under the namespace, a URI under your domain. Pass `--id` to choose one yourself.
Records go to `.ois/<type>s/`, next to the intents that [`ois intent`](/approve-intents/) writes.

## Actors

Every record names who produced, recorded or decided it (specification section 4.4):

```bash
PO=$(ois record actor --kind human --name po-7f3a)
QE=$(ois record actor --kind human --name qe-2c9d)
SUPPORT=$(ois record actor --kind human --name support-4b1e)
CODER=$(ois record actor --kind model --name coder --version 2026-09 --operator acme-ai)
TESTER=$(ois record actor --kind model --name tester --version 2026-08 --operator other-ai)
DEV=$(ois record actor --kind agent --name "Dev Agent" --version 2.1 --autonomy-level 1)
TEST_AGENT=$(ois record actor --kind agent --name "Test Agent" --version 1.3 --autonomy-level 1)
CI=$(ois record actor --kind tool --name "CI build" --version 7)
```

Each command prints the reference, for example `https://ois.acme.example/actors/ci-build@7`, so the
next command can use it.

- **Agents, tools and models** carry a version. When an agent's instructions, tools or settings
  change, record a new `--version`.
- **A model** is an actor of its own, with the organization that operates it as `--operator`.
  What an agent produces or decides names the models it ran on, so a change of model needs no
  new version of the agent.
- **`--autonomy-level`** (0 to 3) says how independently an agent acts, as the profile
  [`autonomy/v0.2`](/profiles/autonomy/v0.2/) defines it; the agent then lists that profile.
- **People:** use a pseudonym as the name. An identity subject must not be an e-mail address (section 12). An actor that signs gets
its key with `--public-key`, see [Sign bundles and passports](/sign/).

## Artifacts

```bash
CODE=$(ois record artifact src/invoice.py --kind code --produced-by "$DEV" --model "$CODER")
COMMIT=$(ois record artifact --commit . --kind code --produced-by "$DEV" --model "$CODER")
BUILD=$(ois record artifact dist/billing-2026.10.4-py3-none-any.whl --kind build \
  --location pkg:pypi/billing@2026.10.4 --produced-by "$CI" --input "$CODE")
IMAGE=$(ois record artifact --digest sha256:4f3c2b1a… --location pkg:oci/billing \
  --kind build --produced-by "$CI" --input "$COMMIT")
```

- **A file in Git** gets its `sha256`, the commit, the repository location
  `git+<origin>@<commit>` (credentials removed) and its path. It must be committed and unchanged.
- **A file elsewhere**, such as a built package, needs `--location`. A Package URL is recommended.
- **A build** names with `--input` what it was made from, down to the code. Its own producer is the
  pipeline, so only this way a reader finds who wrote the code.
- **A commit** (`--commit`) or a known digest (`--digest`, for example an image in a registry)
  needs no file. A commit is named after its origin repository, so the id is the same in every
  clone and in the container image.
- **An artifact an agent produced** names each model the agent ran on with `--model` (rule R19).
  Without it, nothing is written:

  ```
  ois record: R19: producedBy is an agent, so the artifact names the models it ran on; pass --model
  ```

A test that was derived from an intent lists what its producer was given in `--context`:

```bash
TEST=$(ois record artifact tests/test_invoice.py --kind test --produced-by "$TEST_AGENT" \
  --model "$TESTER" --context https://ois.acme.example/intents/INT-7@1#AC-1)
```

The context must be complete (rule R6). Name the runtime that observed it with
`--context-recorded-by`. Until that runtime signs the bundle or passport, the validator reports
the context as self-declared (R12); see [Sign bundles and passports](/sign/).

## Evidence

One result of one test for one criterion:

```bash
EVIDENCE=$(ois record evidence --criterion https://ois.acme.example/intents/INT-7@1#AC-1 \
  --test "$TEST" --subject "$CODE" --derived-from intent --result pass --recorded-by "$CI")
```

`--measure NAME=VALUE` adds a measure, for a criterion with a target ([Measure non-functional
criteria](/measure/)); `--measure responseTime:p95:PT15M=420ms` also states its statistic and
window, and `--environment` where the test ran. `--derived-from` is a claim. The validator checks it against the test's context and producers (R4,
R5). For a test run, [`ois junit --intent`](/link-tests/) writes the evidence in one step.

## Decisions

```bash
ois record decision --gate merge --subject "$CODE" --outcome passed --by "$CI"
ois record decision --gate release --subject "$BUILD" --outcome approved --by "$QE"
ois record decision --gate evidence-revocation --subject "$EVIDENCE" --by "$QE" \
  --rationale "flaky test, see BILL-31"
```

- The decision binds the **digest of its subject**, taken from the subject's record in `.ois/` or
  in `--records`. A release decision cannot be written without it (section 4.6); R16 then compares
  the digests of the build and of its inputs with the passport's subjects.
- For the **well-known gates** of specification section 4.6, the subject and the outcome are
  checked. A merge decision takes code, and a release takes a build. An evidence revocation is always
  `rejected` and states its rationale (R11), and so is the withdrawal of a delegation.
- Intent approvals are written by `ois intent approve`, which also seals the intent.
- **A decision an agent makes** names its models with `--model`, as an artifact does (R19).

### Let an agent decide

An agent decides a gate on its own only with authority a person gave it. That authority is a
decision too, of the gate `delegation`, whose subject is the agent:

```bash
MAY=$(ois record decision --gate delegation --subject "$DEV" --outcome approved --by "$PO" \
  --grant-gate merge --grant-model "$CODER" --valid-until 2027-06-30T00:00:00Z)
ois record decision --gate merge --subject "$COMMIT" --outcome passed --by "$DEV" \
  --model "$CODER" --authority "$MAY"
```

- **`--grant-gate`** names each gate the agent may decide. `--grant-subject` limits the
  delegation to certain subjects, `--grant-model` to certain models, and `--valid-until` ends it.
- **`--authority`** names the delegation a decision rests on. `ois record` checks the decision
  against it (rule R18) and writes nothing outside of it:

  ```
  ois record: R18: delegation https://ois.acme.example/decisions/dev-agent-v2.1-delegation-2055ced2bd1a does not grant the gate release
  ```

- **To withdraw a delegation** before it ends, record a decision with the gate
  `delegation-revocation` and the reason:

  ```bash
  ois record decision --gate delegation-revocation --subject "$MAY" --by "$PO" \
    --rationale "Dev Agent 2.1 is replaced by 2.2"
  ```

  Decisions made before keep their authority. A decision made under the delegation from then on is
  refused:

  ```
  ois record: R18: delegation https://ois.acme.example/decisions/dev-agent-v2.1-delegation-2055ced2bd1a was withdrawn at 2026-12-30T16:31:09Z by https://ois.acme.example/decisions/dev-agent-v2.1-delegation-2055ced2bd1a-delegation-revocation-c4580a9a4b8e, no later than this decision
  ```

- A delegation is made by another actor than the one it names, and a delegate cannot pass its
  authority on. The profile [`regulated/v0.3`](/profiles/regulated/v0.3/) keeps intent approvals
  and release decisions with people, with or without a delegation.

## Findings

A defect or incident, from production, a test, a review or a customer:

```bash
FINDING=$(ois record finding --summary "Rounding is off for credit notes" --severity high \
  --source production --reported-by "$SUPPORT" --intent https://ois.acme.example/intents/INT-7@1 \
  --ticket https://jira.acme.example/browse/BILL-12)
```

Findings never change. To classify or resolve one, record its successor:

```bash
RESOLVED=$(ois record supersede ".ois/findings/${FINDING##*/}.ois.json" --cause implementation \
  --resolved-by "$FIX_EVIDENCE")    # evidence that the fix works
ois record decision --gate finding-resolution --subject "$RESOLVED" --outcome approved --by "$QE"
```

The resolution counts once an actor confirms it who did not produce, record or decide any part of
it (R14). `ois record` refuses a confirmation by such an actor, and a second successor of the same
finding. Until then, a passport that lists the intent carries a warning for an open `high` or
`critical` finding (R13).

## Records never change

Running a command again for the same thing prints the same reference and keeps the file. A
different record under an existing id is refused. Nothing is overwritten, as the specification
requires (section 6.3). Exit code 0 means the record is written or already there. 1 means it
would break a rule or cannot be written as asked, for example without a namespace, and nothing
was written. 2 means a file could not be read or a value cannot be parsed.

## Pass them on

`ois record bundle .ois/ --output ois-bundle.json` packs records into one self-contained bundle,
each record once, and validates it. For a release, [build a Quality Passport](/build-a-passport/).
