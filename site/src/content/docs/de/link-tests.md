---
title: Tests mit Kriterien verknüpfen
description: Nenne in jedem Test einen Kriterien-Schlüssel und mach aus seinem Testbericht Evidence für ein freigegebenes Intent.
---

Sobald ein Intent freigegeben ist ([Intents schreiben und freigeben](/de/approve-intents/)), kann
jeder Test angeben, welches Kriterium er prüft. `ois junit --intent` macht dann aus dem Bericht
des Laufs Evidence für diese Kriterien, und der [Quality Passport](/de/build-a-passport/) bekommt
eine echte Intent-Abdeckung. Jedes Framework, das JUnit XML schreibt, funktioniert, ebenso die
eigenen Berichte von Playwright, Jest, Vitest, Go und .NET
([Erste Schritte](/de/getting-started/#1-einen-testbericht-schreiben)); für Gherkin-Feature-Dateien
siehe [Gherkin und Cucumber verwenden](/de/gherkin-cucumber/).
Die Befehle setzen voraus, dass `ois` installiert und `OIS_NAMESPACE` gesetzt ist
([Erste Schritte](/de/getting-started/#nächste-schritte)).

## 1. In jedem Test das Kriterium nennen

Ein Test nennt sein Kriterium über den Schlüssel, zum Beispiel `AC-1`, an einer Stelle, die im
Bericht ankommt: in einer Property oder Annotation `criterion`, in einem Tag oder einer
Testkategorie oder in seinem Namen, wo der Schlüssel zwischen Zeichen steht, die keine Buchstaben
oder Ziffern sind.

| Framework | Wie ein Test `AC-1` nennt |
| --- | --- |
| pytest | `@pytest.mark.criterion("AC-1")`, mit der `conftest.py` unten |
| pytest-bdd | `@AC-1` am Szenario, mit derselben `conftest.py` |
| JUnit 5 und 6 (Maven) | `@DisplayName("AC-1 rounds down")`, mit der Surefire-Einstellung unten |
| JUnit 5 und 6 (Gradle) | `@DisplayName("AC-1 rounds down")`, das Gradle als Testnamen schreibt |
| Jest | `test('AC-1 rounds down', …)` |
| Vitest | `test('rounds down', { tags: ['AC-1'] }, …)` mit dem JSON-Reporter, oder `AC-1` im Titel |
| Playwright | `test('rounds down', { tag: '@AC-1' }, …)` mit dem JSON-Reporter, `annotation: { type: 'criterion', description: 'AC-1' }`, oder `AC-1` im Titel |
| Go | `t.Run("AC-1 rounds down", …)` |
| xUnit | `[Fact(DisplayName = "AC-1 rounds down")]` |
| MSTest | `[TestCategory("AC-1")]` |

**pytest** schreibt `user_properties` in den Bericht. Diese `conftest.py` macht aus dem Marker
eine, und mit pytest-bdd aus dem Schlüssel-Tag eines Szenarios den Marker:

```python
import re

import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "criterion(key): the criterion a test checks")


def pytest_collection_modifyitems(items):
    for item in items:
        for mark in item.iter_markers("criterion"):
            item.user_properties.append(("criterion", mark.args[0]))


@pytest.hookimpl(optionalhook=True)
def pytest_bdd_apply_tag(tag, function):  # pytest-bdd: a scenario tag such as @AC-1
    if re.fullmatch(r"[A-Z][A-Z0-9]*-[0-9]+", tag):
        return pytest.mark.criterion(tag)(function)
    return None
```

Mit pytest-bdd ist das Test-Artefakt das Modul, das `scenarios()` aufruft, nicht die Feature-Datei.
Um die Feature-Datei festzuhalten und zu prüfen, ob jedes Szenario wie sein Kriterium formuliert
ist, starte pytest mit `--cucumberjson=cucumber.json` und erfasse den Bericht mit
[`ois cucumber`](/de/gherkin-cucumber/).

**JUnit mit Maven Surefire** schreibt Methodennamen, ausser es soll Anzeigenamen schreiben:

```xml
<plugin>
  <groupId>org.apache.maven.plugins</groupId>
  <artifactId>maven-surefire-plugin</artifactId>
  <configuration>
    <statelessTestsetReporter implementation="org.apache.maven.plugin.surefire.extensions.junit5.JUnit5Xml30StatelessReporter">
      <usePhrasedTestCaseMethodName>true</usePhrasedTestCaseMethodName>
    </statelessTestsetReporter>
  </configuration>
</plugin>
```

**Vitest** nimmt nur Tags an, die in seiner Konfiguration deklariert sind, zum Beispiel
`test: { tags: [{ name: 'AC-1' }] }`.

**Der JUnit-Reporter von Playwright** schreibt Annotationen als Properties, wenn er dafür
eingestellt ist; Tags kommen nur im JSON-Reporter an:

```ts
reporter: [['junit', { outputFile: 'results.xml', embedAnnotationsAsProperties: true }]]
```

`@Tag` von JUnit, `[Trait]` von xUnit und die Anzeigenamen von MSTest kommen nicht im Bericht an;
nimm deshalb eine der Formen aus der Tabelle. Mit `jest-junit` setzt du `addFileAttribute: 'true'`,
damit sich jeder Test seiner Datei zuordnen lässt; der eigene JSON-Bericht von Jest enthält sie.

## 2. Den Build vor dem Testlauf erfassen

Evidence zählt für einen Build nur, wenn sie nach der Erfassung des Builds beobachtet wurde.
Erfasse das Build-Artefakt direkt nach dem Bauen, mit dem Commit, aus dem es entstand, und den
Actor, der die Tests geschrieben hat:

```bash
DEV=$(ois record actor --kind human --name dev-3a8e)
COMMIT=$(ois record artifact --commit . --kind code --produced-by "$DEV")
CI=$(ois record actor --kind tool --name "CI build" --version 7)
BUILD=$(ois record artifact dist/billing-2026.10.4-py3-none-any.whl --kind build \
  --location pkg:pypi/billing@2026.10.4 --produced-by "$CI" --input "$COMMIT")
QE=$(ois record actor --kind human --name qe-2c9d)
```

Die Pipeline hat den Build erzeugt, aber seinen Code nicht geschrieben; `--input` führt zu dem, der
es getan hat. War es ein Agent, nenne seine Modelle mit `--model`
([Artefakte](/de/record/#artefakte)).

## 3. Den Lauf aufzeichnen

Nach den Tests:

```bash
ois junit build/test-results/test/*.xml \
  --intent https://ois.acme.example/intents/INT-7@1 \
  --test-producer "$QE" --subject "$BUILD" --written-from-intent
```

Nach einer Zeile pro geschriebenem Record meldet es:

```
ois junit: 2 results: 2 derived from the intent, 0 not
ois junit: 2 tests without a criterion key
```

- **Evidence** pro Test und genanntem Kriterium: `pass`, `fail`, `skipped` oder `error`. Ein Test,
  der mehrmals lief, behält sein schlechtestes Ergebnis. Tests ohne Schlüssel werden gezählt und
  ausgelassen.
- **Ein Test-Artefakt** pro Testdatei, festgelegt durch ihren `sha256` und den Commit, erzeugt von
  `--test-producer`: von dem, der die Tests geschrieben hat. Hat ein Agent sie geschrieben, gib
  mit `--test-model` jedes Modell an, auf dem er lief
  ([Artefakte, Entscheidungen und Findings festhalten](/de/record/#actors)); Regel R19 verlangt
  es, und ohne wird der Lauf abgelehnt.
- **`--subject`** nennt den Code oder Build unter Test, damit die Evidence für dessen Release
  zählt.
- **`--intent`** nennt das Intent in der Version, für die die Tests geschrieben wurden. Ohne es
  gilt der Lauf für jedes Intent in `.ois/` in seiner neuesten freigegebenen Version
  ([Mehrere Intents in einer Testsuite](#5-mehrere-intents-in-einer-testsuite)), und die
  Pipeline bleibt gleich, wenn ein Intent eine neue Version bekommt.
- Ein Schlüssel, der kein Kriterium des Intents ist, oder ein Test, dessen Datei nicht in Git
  liegt, bekommt keine Evidence und wird gemeldet. (In einem Level-1-Bundle wird ein solcher Test
  stattdessen durch den Commit festgelegt.)

Die Records landen in `.ois/`, wo [`ois passport build`](/de/build-a-passport/) sie findet; wenn
es Evidence für Intents aufzeichnet, schreibt `ois junit` kein Bundle. Fehlermeldungen und Stacktraces werden nicht übernommen.

**In der CI** sind Intents und ihre Freigaben in `.ois/` committet, während Evidence pro Lauf
entsteht. Gib die Records des Laufs als Artefakt an den Release-Job weiter: Lade `.ois/` selbst hoch
oder ein in sich geschlossenes Bundle davon, geschrieben mit `ois record bundle .ois/ --output ois-bundle.json`.

## 4. Aus dem Intent abgeleitet?

Die Intent-Abdeckung zählt nur Evidence mit `derivedFrom: intent`, von Tests, die das Kriterium
und nicht den Code gesehen haben (Regeln R4 und R5). `ois junit` kann nicht beobachten, wie ein
Test geschrieben wurde, und stützt sich deshalb auf das, was festgehalten ist:

- **`--written-from-intent`** sagt, dass die Tests aus den genannten Kriterien geschrieben wurden,
  ohne den Code. Es hält diese Kriterien als Kontext der Testdatei fest, erklärt von dir. Der
  Validator meldet den Kontext als selbst deklariert (R12); er zählt in `intentCoverage`, nicht in
  `intentCoverageAttested`.
- **Ein bereits festgehaltenes Test-Artefakt**, zum Beispiel von der Laufzeitumgebung eines
  Test-Agenten mit [`ois record artifact --context … --context-recorded-by …`](/de/record/), wird
  für dieselbe Datei wiederverwendet. Sein Kontext entscheidet, und wenn eine Signatur dieser
  Laufzeitumgebung ihn abdeckt, gilt er als bestätigt.
- **Ohne beides** sagt die Evidence `derivedFrom: unknown`: ehrlich, und trotzdem ein Nachweis
  dessen, was gelaufen ist.

Wenn Tests und Subject vom selben Actor stammen oder ein festgehaltener Kontext Code enthält, sagt
die Evidence `unknown`, und der Grund wird gemeldet. Der Produzent eines Builds ist
die Pipeline, die Prüfung sieht also nicht, wer den Code darin geschrieben hat: Lass
`--written-from-intent` weg, wenn einer von ihnen die Tests geschrieben hat.

## 5. Mehrere Intents in einer Testsuite

Ein Schlüssel wie `AC-1` ist nur innerhalb seines Intents eindeutig; dort bleibt er über alle
Versionen gleich. Überall eindeutig ist die Referenz eines Kriteriums: Intent, Version und
Schlüssel, zum Beispiel `https://ois.acme.example/intents/INT-7@1#AC-1`.

Ein Lauf zeichnet Evidence für mehrere Intents auf. Wiederhole `--intent`, oder lass es weg, dann
gilt der Lauf für jedes Intent in `.ois/` in seiner neuesten freigegebenen Version:

```bash
ois junit build/test-results/test/*.xml \
  --test-producer "$QE" --subject "$BUILD" --written-from-intent
```

- **Ein Schlüssel, den eines der Intents hat,** zählt für dieses Intent.
- **Ein Schlüssel, den mehrere haben,** braucht zusätzlich das Intent. Der Test nennt es mit dem
  letzten Teil der Intent-ID, `INT-7` für `https://ois.acme.example/intents/INT-7`, an denselben
  Stellen wie den Schlüssel: `INT-7 AC-1 rounds down` als Name, `INT-7` als zweites Tag oder
  `INT-7 AC-1` als `criterion`-Property.
- **Ein Test, der ein Intent nennt,** zählt nur für dieses Intent.

Nimm eine Suite mit den Tests `INT-7 AC-1 rounds down`, `INT-7 AC-2 rejects a negative amount`,
`INT-8 AC-1 a reminder names the rounded total`, `AC-3 a reminder follows after thirty days` und
`AC-1 no reminder before thirty days`. Beide Intents haben ein `AC-1`, nur `INT-8` hat ein `AC-3`:

```
ois junit: 4 results: 4 derived from the intent, 0 not
ois junit: 1 test without a criterion key
ois junit: no evidence: tests/reminders.test.js > AC-1 no reminder before thirty days: AC-1 is a criterion of INT-7 and INT-8; name one of them with the key
```

`ois junit` rät nicht: Ein Schlüssel, der zu mehreren Intents passt, ergibt keine Evidence. Ein
Lauf mit `--intent` nur für `INT-7` lässt die Tests aus, die ein anderes Intent aus den Records
nennen, und zählt sie:

```
ois junit: 1 test for another intent among the records
```

Ein Test, der kein Intent nennt, zählt für die Intents des Laufs. Lass in einer Suite für mehrere
Intents, deren Schlüssel sich wiederholen, jeden Test sein Intent nennen.

Eine Testdatei ist ein Artefakt mit einem Kontext. Mit `--written-from-intent` enthält er die
Kriterien aller Intents, die die Tests der Datei nennen, wenn sie in einem Lauf aufgezeichnet
werden. Bei einem Lauf pro Intent behält die Datei den Kontext des ersten Laufs, und Evidence für
die anderen Intents sagt `derivedFrom: unknown`.
