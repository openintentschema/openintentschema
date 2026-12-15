---
title: Use Gherkin and Cucumber
description: Turn feature files into an intent and a Cucumber run into evidence derived from it.
---

Teams that write acceptance criteria as Gherkin feature files already have most of an intent.
`ois intent from-gherkin` turns the feature files into one, and `ois cucumber` turns the run of
those scenarios into evidence. Both are part of the [`ois-tools`](/develop/tools/) package. A
scenario that runs exactly as its approved criterion is worded counts as derived from the intent,
without any further step. The commands assume `ois` is installed and `OIS_NAMESPACE` is set
([Getting started](/getting-started/#next-steps)).

## 1. Tag each scenario with its key

A tag names the criterion a scenario stands for. The key stays the same across versions, so
renaming a scenario does not break the link:

```gherkin
Feature: Invoices round to five Rappen
  Background:
    Given the currency is CHF

  @AC-1
  Scenario: Round down
    Given an invoice total of CHF 10.02
    When the invoice is issued
    Then the amount due is CHF 10.00

  @AC-2
  Scenario Outline: Reject negative amounts
    When an amount of <amount> is entered
    Then the invoice is rejected

    Examples:
      | amount |
      | -1     |

  Scenario: Exploratory, large totals
    Given an invoice total of CHF 999999.99
    When the invoice is issued
```

Keys look like `AC-1` or `REQ-12` by default; `--key-pattern` takes another regular expression.
Scenarios without a key tag, for example exploratory ones, are left out.

## 2. Write and approve the intent

```bash
ois intent from-gherkin features/rounding.feature --id https://ois.acme.example/intents/INT-7
PO=$(ois record actor --kind human --name po-7f3a)   # the product owner, who wrote the scenarios
ois intent approve .ois/intents/INT-7-v1.ois.yaml --by "$PO"
```

Each keyed scenario becomes a criterion in `gherkin` notation. Its statement is the scenario's
steps with the background before them, and for an outline its examples. The title is the
feature's name. `--produced-by` names who wrote the scenarios; for an agent, add `--model` with
the model it ran on. Approve it as any other intent ([Write and approve intents](/approve-intents/)).

## 3. Run the scenarios with a report

`ois cucumber` reads [Cucumber Messages](https://github.com/cucumber/messages), the structured
output that Cucumber recommends, Cucumber JSON and the JSON of behave:

| Runner | Option | Report |
| --- | --- | --- |
| cucumber-js | `--format message:cucumber.ndjson` | Cucumber Messages |
| cucumber-jvm | `cucumber.plugin=message:cucumber.ndjson`, or `json:cucumber.json` | Cucumber Messages or Cucumber JSON |
| Godog | `Format: "cucumber:cucumber.json"` in `godog.Options` | Cucumber JSON |
| pytest-bdd | `--cucumberjson=cucumber.json` | Cucumber JSON |
| behave | `--format json --outfile behave.json` | behave JSON |

The JSON reports carry no scenario text that could be compared, only where each scenario is.
`ois cucumber` reads the scenario from the feature file in the checkout, so record the run from
the commit it ran on, and takes the moment the report was written as the time of the evidence.
cucumber-jvm names feature files on the class path, such as `classpath:features/rounding.feature`;
`ois cucumber` takes the one file in Git whose path ends that way.

## 4. Record the run

With the build recorded before the run, as for any test
([Link tests to criteria](/link-tests/#2-record-the-build-before-the-tests-run)):

```bash
ois cucumber cucumber.ndjson --intent https://ois.acme.example/intents/INT-7@1 \
  --test-producer "$PO" --subject "$BUILD"         # or cucumber.json, behave.json
```

After one line per record it writes, it reports:

```
ois cucumber: 2 results: 2 derived from the intent, 0 not
ois cucumber: no evidence: features/rounding.feature: Exploratory, large totals (no key tag)
```

- **Evidence** per executed scenario, an outline once per example row. A failed step gives
  `fail`, an undefined or ambiguous step `error`, a skipped or pending one `skipped`.
- **A test artifact** per feature file, pinned by its `sha256` and commit, produced by
  `--test-producer`: whoever wrote the scenarios. For an agent, add `--test-model` for each
  model it ran on (rule R19).
- **`derivedFrom: intent`** where a scenario is worded exactly as its approved criterion. The test
  then *is* the criterion; `ois cucumber` checks this and records it as the test's context, with
  itself as `contextRecordedBy`. That actor carries no `identity`, so rule R12 reports the
  context as self-declared. Name the pipeline that runs `ois cucumber` and signs the bundle with
  `--context-recorded-by "$PIPELINE"` instead; its signature then makes the context attested
  ([Sign bundles and passports](/sign/)).
- **A scenario that differs** from its criterion, because one of them changed, is recorded with
  `derivedFrom: unknown` and reported. Approve a new intent version, or bring the scenario back
  in line.

The records go to `.ois/`, where [`ois passport build`](/build-a-passport/) finds them. Error
messages and stack traces from the run are not copied.

## 5. Several features in one run

A Cucumber run usually covers every feature, and each feature is an intent of its own whose keys
start at `AC-1` again. Tag each feature with its intent, by the last part of the intent's id:

```gherkin
@INT-7
Feature: Invoices round to five Rappen
```

Tags are inherited, so every scenario of the feature names `INT-7`; a rule or a single scenario
can carry the tag as well. `ois intent from-gherkin` does not take it for a key. Then record the
run without `--intent`, for each intent in `.ois/` in its latest approved version, or repeat
`--intent`:

```bash
ois cucumber cucumber.ndjson --test-producer "$PO" --subject "$BUILD"
```

For the feature above, a second one tagged `@INT-8` with two scenarios, and a third without an
intent tag, it reports:

```
ois cucumber: 4 results: 4 derived from the intent, 0 not
ois cucumber: no evidence: features/archive.feature: An archived invoice keeps its total (AC-1 is a criterion of INT-7 and INT-8; name one of them with the key)
ois cucumber: no evidence: features/rounding.feature: Exploratory, large totals (no key tag)
```

- **A key tag** counts for the one intent that has such a criterion: among the intents the
  scenario names, or among all intents of the run if it names none.
- **A key that fits several intents** gives no evidence and is reported; `ois cucumber` does not
  guess.
- **A scenario that names an intent the run is not for** gives no evidence and is counted.

## What it does not show

The scenario text is independent of the code when it is written by someone other than the
developers, and rule R5 checks that. The step definitions that make a scenario run are code,
usually written by developers; what a step really checks lives there, and OIS does not describe
it. Review step definitions like any other test code.
