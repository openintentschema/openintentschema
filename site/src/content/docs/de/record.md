---
title: Artefakte, Entscheidungen und Findings erfassen
description: Schreibe die Actors, Artefakte, Evidence, Entscheidungen und Findings einer Lieferung mit ois record, Digests inklusive.
---

Zwischen einem freigegebenen Intent und einem Quality Passport liegen die Records der Lieferung selbst:
wer daran gearbeitet hat, was dabei entstanden ist, welche Tests bestanden haben, welche Gates
entschieden wurden und welche Fehler aufgetaucht sind. `ois record`, Teil des Pakets
[`ois-tools`](/de/develop/tools/), schreibt jeden davon mit einem Befehl. Es berechnet Digests, IDs
und Zeitstempel, prüft den Record und gibt die Referenz aus, mit der andere Records auf ihn verweisen.

## Einrichten

```bash
pip install ois-tools              # or: uv tool install ois-tools
export OIS_NAMESPACE=https://ois.acme.example
```

IDs werden unter dem Namespace abgeleitet, einer URI unter deiner Domain. Mit `--id` wählst du selbst
eine. Records landen in `.ois/<type>s/`, neben den Intents, die [`ois intent`](/de/approve-intents/) schreibt.

## Actors

Jeder Record nennt, wer ihn produziert, erfasst oder entschieden hat (Spezifikation Abschnitt 4.4):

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

Jeder Befehl gibt die Referenz aus, zum Beispiel `https://ois.acme.example/actors/ci-build@7`, damit
der nächste Befehl sie verwenden kann.

- **Agenten, Werkzeuge und Modelle** tragen eine Version. Ändern sich Anweisungen, Werkzeuge oder
  Einstellungen eines Agenten, erfasse eine neue `--version`.
- **Ein Modell** ist ein eigener Actor, mit der Organisation, die es betreibt, als `--operator`.
  Was ein Agent produziert oder entscheidet, nennt die Modelle, auf denen er lief. Ein
  Modellwechsel braucht deshalb keine neue Version des Agenten.
- **`--autonomy-level`** (0 bis 3) sagt, wie selbstständig ein Agent handelt, wie es das Profil
  [`autonomy/v0.2`](/de/profiles/autonomy/v0.2/) definiert; der Agent führt dann dieses Profil
  auf.
- **Personen:** Verwende ein Pseudonym als Namen. Das Subjekt einer Identität darf
keine E-Mail-Adresse sein (Abschnitt 12). Ein Actor, der signiert, erhält seinen Schlüssel mit
`--public-key`, siehe [Bundles und Passports signieren](/de/sign/).

## Artefakte

```bash
CODE=$(ois record artifact src/invoice.py --kind code --produced-by "$DEV" --model "$CODER")
COMMIT=$(ois record artifact --commit . --kind code --produced-by "$DEV" --model "$CODER")
BUILD=$(ois record artifact dist/billing-2026.10.4-py3-none-any.whl --kind build \
  --location pkg:pypi/billing@2026.10.4 --produced-by "$CI" --input "$CODE")
IMAGE=$(ois record artifact --digest sha256:4f3c2b1a… --location pkg:oci/billing \
  --kind build --produced-by "$CI" --input "$COMMIT")
```

- **Eine Datei in Git** erhält ihren `sha256`, den Commit, den Repository-Ort
  `git+<origin>@<commit>` (ohne Zugangsdaten) und ihren Pfad. Sie muss committet und unverändert sein.
- **Eine Datei anderswo**, etwa ein gebautes Paket, braucht `--location`. Empfohlen ist eine Package URL.
- **Ein Build** nennt mit `--input`, woraus er entstand, bis hin zum Code. Sein eigener Produzent ist
  die Pipeline, nur so findet ein Leser also heraus, wer den Code geschrieben hat.
- **Ein Commit** (`--commit`) oder ein bekannter Digest (`--digest`, zum Beispiel ein Image in einer
  Registry) braucht keine Datei. Ein Commit wird nach seinem Origin-Repository benannt, daher ist die
  ID in jedem Klon und im Container-Image dieselbe.
- **Ein Artefakt, das ein Agent produziert hat,** nennt mit `--model` jedes Modell, auf dem der
  Agent lief (Regel R19). Ohne wird nichts geschrieben:

  ```
  ois record: R19: producedBy is an agent, so the artifact names the models it ran on; pass --model
  ```

Ein Test, der aus einem Intent abgeleitet wurde, listet in `--context` auf, was sein Produzent erhalten hat:

```bash
TEST=$(ois record artifact tests/test_invoice.py --kind test --produced-by "$TEST_AGENT" \
  --model "$TESTER" --context https://ois.acme.example/intents/INT-7@1#AC-1)
```

Der Kontext muss vollständig sein (Regel R6). Nenne mit `--context-recorded-by` die
Laufzeitumgebung, die ihn beobachtet hat. Bis diese Laufzeitumgebung das Bundle oder den Passport
signiert, meldet der Validator den Kontext als selbst deklariert (R12); siehe
[Bundles und Passports signieren](/de/sign/).

## Evidence

Ein Ergebnis eines Tests für ein Kriterium:

```bash
EVIDENCE=$(ois record evidence --criterion https://ois.acme.example/intents/INT-7@1#AC-1 \
  --test "$TEST" --subject "$CODE" --derived-from intent --result pass --recorded-by "$CI")
```

`--measure NAME=VALUE` fügt einen Messwert hinzu, für ein Kriterium mit Ziel ([Nicht funktionale
Kriterien messen](/de/measure/)); `--measure responseTime:p95:PT15M=420ms` nennt zusätzlich seine
Statistik und sein Fenster, und `--environment`, wo der Test lief. `--derived-from` ist eine Behauptung. Der Validator prüft sie gegen den Kontext und die Produzenten
des Tests (R4, R5). Für einen Testlauf schreibt [`ois junit --intent`](/de/link-tests/) die Evidence in
einem Schritt.

## Entscheidungen

```bash
ois record decision --gate merge --subject "$CODE" --outcome passed --by "$CI"
ois record decision --gate release --subject "$BUILD" --outcome approved --by "$QE"
ois record decision --gate evidence-revocation --subject "$EVIDENCE" --by "$QE" \
  --rationale "flaky test, see BILL-31"
```

- Die Entscheidung bindet den **Digest ihres Subjekts**, entnommen aus dem Record des Subjekts in
  `.ois/` oder in `--records`. Ohne ihn lässt sich keine Release-Entscheidung schreiben (Abschnitt 4.6); R16
  vergleicht dann die Digests des Builds und seiner Inputs mit den Subjekten des Passports.
- Bei den **vordefinierten Gates** aus Spezifikation Abschnitt 4.6 werden Subjekt und Ergebnis
  geprüft. Eine Merge-Entscheidung nimmt Code, ein Release einen Build. Ein Evidence-Widerruf ist
  immer `rejected` und nennt seine Begründung (R11), ebenso der Widerruf einer Delegation.
- Intent-Freigaben schreibt `ois intent approve`, das das Intent zugleich versiegelt.
- **Eine Entscheidung, die ein Agent trifft,** nennt seine Modelle mit `--model`, wie ein Artefakt
  (R19).

### Einen Agenten entscheiden lassen

Ein Agent entscheidet ein Gate nur dann selbst, wenn ihm eine Person die Befugnis dazu gegeben
hat. Auch diese Befugnis ist eine Entscheidung, mit dem Gate `delegation` und dem Agenten als
Subjekt:

```bash
MAY=$(ois record decision --gate delegation --subject "$DEV" --outcome approved --by "$PO" \
  --grant-gate merge --grant-model "$CODER" --valid-until 2027-06-30T00:00:00Z)
ois record decision --gate merge --subject "$COMMIT" --outcome passed --by "$DEV" \
  --model "$CODER" --authority "$MAY"
```

- **`--grant-gate`** nennt jedes Gate, das der Agent entscheiden darf. `--grant-subject`
  beschränkt die Delegation auf bestimmte Subjekte, `--grant-model` auf bestimmte Modelle, und
  `--valid-until` beendet sie.
- **`--authority`** nennt die Delegation, auf der eine Entscheidung beruht. `ois record` prüft
  die Entscheidung dagegen (Regel R18) und schreibt nichts, was darüber hinausgeht:

  ```
  ois record: R18: delegation https://ois.acme.example/decisions/dev-agent-v2.1-delegation-2055ced2bd1a does not grant the gate release
  ```

- **Um eine Delegation** vor ihrem Ende **zu widerrufen,** erfasse eine Entscheidung mit dem Gate
  `delegation-revocation` und dem Grund:

  ```bash
  ois record decision --gate delegation-revocation --subject "$MAY" --by "$PO" \
    --rationale "Dev Agent 2.1 is replaced by 2.2"
  ```

  Frühere Entscheidungen behalten ihre Befugnis. Eine Entscheidung, die ab dann unter der
  Delegation getroffen wird, wird abgelehnt:

  ```
  ois record: R18: delegation https://ois.acme.example/decisions/dev-agent-v2.1-delegation-2055ced2bd1a was withdrawn at 2026-12-30T16:31:09Z by https://ois.acme.example/decisions/dev-agent-v2.1-delegation-2055ced2bd1a-delegation-revocation-c4580a9a4b8e, no later than this decision
  ```

- Eine Delegation erteilt ein anderer Actor als der, den sie nennt, und ein Delegierter kann
  seine Befugnis nicht weitergeben. Das Profil [`regulated/v0.3`](/de/profiles/regulated/v0.3/)
  lässt Intent-Freigaben und Release-Entscheidungen bei Menschen, mit oder ohne Delegation.

## Findings

Ein Fehler oder Vorfall, aus der Produktion, einem Test, einem Review oder von einem Kunden:

```bash
FINDING=$(ois record finding --summary "Rounding is off for credit notes" --severity high \
  --source production --reported-by "$SUPPORT" --intent https://ois.acme.example/intents/INT-7@1 \
  --ticket https://jira.acme.example/browse/BILL-12)
```

Findings ändern sich nie. Um eines zu klassifizieren oder aufzulösen, erfasst du seinen Nachfolger:

```bash
RESOLVED=$(ois record supersede ".ois/findings/${FINDING##*/}.ois.json" --cause implementation \
  --resolved-by "$FIX_EVIDENCE")    # evidence that the fix works
ois record decision --gate finding-resolution --subject "$RESOLVED" --outcome approved --by "$QE"
```

Die Auflösung zählt, sobald ein Actor sie bestätigt, der keinen Teil davon produziert, erfasst oder
entschieden hat (R14). `ois record` lehnt eine Bestätigung durch einen solchen Actor ab, ebenso einen
zweiten Nachfolger desselben Findings. Bis dahin trägt ein Passport, der das Intent auflistet, bei
einem offenen Finding mit `high` oder `critical` eine Warnung (R13).

## Records ändern sich nie

Führst du einen Befehl für dieselbe Sache erneut aus, gibt er dieselbe Referenz aus und behält die
Datei. Ein anderer Record unter einer bestehenden ID wird abgelehnt. Nichts wird überschrieben, wie es
die Spezifikation verlangt (Abschnitt 6.3). Exit-Code 0 bedeutet, dass der Record geschrieben wurde
oder schon vorhanden ist. 1 bedeutet, dass er eine Regel verletzen würde oder nicht wie verlangt
geschrieben werden kann, zum Beispiel ohne Namespace, und nichts geschrieben wurde. 2 bedeutet, dass
eine Datei nicht gelesen werden konnte oder sich ein Wert nicht auswerten lässt.

## Weitergeben

`ois record bundle .ois/ --output ois-bundle.json` packt Records in ein in sich geschlossenes Bundle,
jeden Record einmal, und validiert es. Für ein Release [erstellst du einen Quality Passport](/de/build-a-passport/).
