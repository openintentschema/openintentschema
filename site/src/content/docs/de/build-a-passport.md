---
title: Einen Quality Passport erstellen
description: Sammle die Records hinter einem Release in einem Quality Passport und prüfe ihn.
---

Ein Quality Passport sammelt die Intents, Evidence, Entscheidungen und Findings hinter einem Release,
damit ein Auditor, ein Kunde oder eine Aufsichtsbehörde es ohne Zugriff auf deine Werkzeuge prüfen
kann ([Spezifikation Abschnitt 8](/de/specification/quality-passport/)). `ois passport`, Teil des
Pakets [`ois-tools`](/de/develop/tools/), stellt einen aus den Records zusammen, die du bereits hast.
Die Befehle setzen voraus, dass `ois` installiert und `OIS_NAMESPACE` gesetzt ist
([Erste Schritte](/de/getting-started/#nächste-schritte)).

## Was hineingehört

- **Die freigegebenen Intents** mit ihren Freigabe-Entscheidungen, zum Beispiel mit
  [`ois intent`](/de/approve-intents/) geschrieben.
- **Evidence** und die Test- und Code-Artefakte, auf die sie verweist, zum Beispiel aus
  [`ois junit`](/de/getting-started/) oder aus Tests, die aus den Intents abgeleitet wurden.
- **Das Build-Artefakt** des Release mit seinem Digest und **die Actors**, die jeder Record nennt:
  wer freigegeben hat, wer gebaut hat, wer über das Release entscheidet und wer den Passport ausstellt.
  [`ois record`](/de/record/) schreibt sie; erfasse den Build direkt nach dem Bauen, bevor die Tests
  laufen ([Tests mit Kriterien verknüpfen](/de/link-tests/#2-den-build-vor-dem-testlauf-erfassen)):

  ```bash
  DEV=$(ois record actor --kind human --name dev-3a8e)
  COMMIT=$(ois record artifact --commit . --kind code --produced-by "$DEV")
  CI=$(ois record actor --kind tool --name "CI build" --version 7)
  BUILD=$(ois record artifact dist/billing-2026.10.4-py3-none-any.whl --kind build \
    --location pkg:pypi/billing@2026.10.4 --produced-by "$CI" --input "$COMMIT")
  RM=$(ois record actor --kind human --name release-manager-1d2e)
  ISSUER=$(ois record actor --kind tool --name "Passport issuer" --version 1)
  ```

- **Offene Findings** zu den aufgeführten Intents, damit der Passport keine bekannten Fehler verbirgt,
  und die Entscheidungen, die frühere aufgelöst haben (`ois record finding`, `supersede` und `decision`).

Ein Passport muss in sich geschlossen sein: Jede Referenz darin wird zu einem Record in ihm aufgelöst (Regel R10).

## Erstellen

```bash
ois passport build .ois/ --release-name billing --release-version 2026.10.4 \
  --build "$BUILD" --issuer "$ISSUER" --approve-release-by "$RM" --output passport.json
```

- **Eingaben** sind Record- oder Bundle-Dateien oder ganze Verzeichnisse wie `.ois/`, in JSON oder
  YAML; füge die Bundles oder `.ois/`-Ordner hinzu, die deine Testjobs als Artefakte weitergegeben
  haben. Derselbe Record in mehreren Eingaben wird einmal übernommen. Zwei verschiedene Records mit
  derselben ID werden abgelehnt.
- **Intents:** Jedes Intent wird in seiner neuesten freigegebenen Version aufgeführt, wie Regel R15
  empfiehlt. Mit `--intent` wählst du sie selbst aus, mit `--scope` grenzt du die Kriterien ein.
- **Release-Entscheidung:** `--approve-release-by` erfasst, wer das Release freigegeben hat, gebunden an
  den Digest des Builds (Regel R16). Lass die Option weg, wenn dein Release-Gate die Entscheidung
  bereits erfasst hat, zum Beispiel mit `ois record decision --gate release`: `ois passport build`
  lehnt eine zweite Freigabe für denselben Build ab.
- **Subjekt:** Das Subjekt des Statements ist das Build-Artefakt mit seinem Digest. Damit vergleicht
  ein Konsument das Artefakt, das er erhalten hat. Ein Release aus mehreren Teilen führt jeden
  davon auf ([unten](#ein-release-aus-mehreren-teilen)).
- **Abdeckung:** Der Passport meldet in `assessments` die Intent-Abdeckung nach der
  [Referenzmethode](/de/methods/basic-intent-coverage/v0.3/). Mit `--per-intent` meldet er sie
  zusätzlich für jedes aufgeführte Intent einzeln. Lass sie mit `--no-coverage` weg, wenn du deine
  eigene Methode meldest.

`ois passport` validiert den Passport, bevor es ihn schreibt. Würde er eine Regel verletzen, nennt es
die Regel und schreibt nichts. Warnungen, etwa zu selbst deklarierten Kontexten (R12) oder offenen
Findings mit hohem Schweregrad (R13), werden angezeigt, und der Passport wird geschrieben.

### Ein Release aus mehreren Teilen

Ein Release liefert oft mehr als eine Sache aus, zum Beispiel zwei Container-Images. Halte jeden
Teil fest, und das Release als Build, der sie als `--input` aufführt:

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

Das Statement nennt dann beide Teile, jeden mit dem Digest, den ein Konsument vergleichen kann:

```json
"subject": [
  { "name": "billing-api", "digest": { "sha256": "4f3c2b1a…" } },
  { "name": "billing-web", "digest": { "sha256": "9a8b7c6d…" } }
]
```

Eine Release-Entscheidung deckt jedes Subjekt ab: Jedes ist der freigegebene Build oder einer
seiner Inputs (Regel R16). Ohne `NAME=` heisst ein Subjekt wie die Location seines Artefakts.
Alles andere wird abgelehnt:

```
ois passport: the subject https://ois.acme.example/artifacts/billing-2026-10-4-py3-none-any-whl-1f148121b804 is neither the build https://ois.acme.example/artifacts/release-json-81ffa6561230 nor one of its inputs, so the release decision does not cover it (R16)
```

## Prüfen

Jeder kann einen Passport mit dem Validator prüfen und die Abdeckung nachrechnen, die er deklariert:

```bash
ois validate passport.json
ois coverage passport.json
```

Für das ausgearbeitete Beispiel der Spezifikation:

```
https://ois.acme.example/intents/INT-142@1#AC-1  not covered
    no evidence
https://ois.acme.example/intents/INT-142@1#AC-2  covered  https://ois.acme.example/evidence/EV-9021
intentCoverage 0.5 (declared 0.5)
intentCoverageAttested 0.0
intentCoverageWeighted 0.5
intentCoverageDiverse 0.5
```

`ois coverage` zeigt pro Kriterium, welche Evidence zählt und warum der Rest nicht zählt. Evidence
für ein Kriterium mit Ziel zählt nur, wenn sie das Ziel unter dessen Bedingungen erfüllt
([Nicht funktionale Kriterien messen](/de/measure/#4-die-bedingungen-eines-ziels-angeben)). Bevor der Passport existiert, zeigt
`ois coverage .ois/ --build "$BUILD"`, was noch fehlt.

Beide Befehle vergleichen die deklarierten Werte mit den berechneten (Regel R21) und enden mit
Exit-Code 1, wenn einer nicht übereinstimmt. Hätte das Beispiel 0.9 deklariert:

```
passport.json: violation [R21] $.predicate.assessments[0].value: declared intentCoverage 0.9, computed 0.5
```

Ein deklarierter Wert stimmt überein, wenn er höchstens eine halbe Einheit seiner letzten
Nachkommastelle abweicht, wobei mindestens zwei Stellen zählen: Für ein Drittel stimmen 0.33 und
0.3333, 0.3 nicht. `intentCoverageAttested` wird nur in einem Passport verglichen, dessen Signaturen
alle verifiziert sind; sonst meldet der Validator als Info, dass er den Wert nicht geprüft hat.

`--format markdown` schreibt dasselbe als Tabellen, für die Zusammenfassung eines CI-Jobs oder
einen Kommentar im Pull Request. Auf GitHub:

```yaml
- run: ois coverage .ois/ --build "$BUILD" --format markdown >> "$GITHUB_STEP_SUMMARY"
```

`intentCoverageAttested` zählt nur Evidence, deren Testkontext von einem anderen Actor erfasst wurde,
der den Passport signiert hat (Regel R12). In einem unsignierten Passport ist der Wert 0.
`intentCoverageDiverse` zählt nur Evidence, deren Test und Subjekt mit verschiedenen Modellen
entstanden sind, oder bei der eines der beiden kein Modell nennt und von einer Person stammt.

### Unter einem Mindestwert abbrechen

Mit `--min` schlägt der Job fehl, wenn ein Messwert unter einem Mindestwert liegt, angegeben als
Anteil von 0 bis 1. Mit `--per-intent` wird zusätzlich die Coverage jedes Intents gezeigt, und der
Mindestwert gilt für jeden Intent statt für alle Kriterien zusammen. So verdeckt ein gut
abgedeckter Intent keinen anderen:

```bash
ois coverage .ois/ --build "$BUILD" --per-intent --min intentCoverage=0.8
```

Für die Records des ausgearbeiteten Beispiels, ohne Scope:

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

Der Befehl endet mit Exit-Code 1 und nennt jeden Wert unter seinem Mindestwert. Wiederhole `--min`
für mehrere Messwerte, zum Beispiel `--min intentCoverageAttested=0.5`. Er prüft nur: Wer das
Release freigegeben hat, wird weiterhin als Release-Entscheidung erfasst.

## Signieren

Konformität nach Level 3 verlangt einen signierten Passport, und ein Empfänger kann ihn dann seinem
Aussteller zuordnen. Ergänze `ois passport build` um `--sign issuer.key` (und den Schlüssel der
Laufzeitumgebung, die die Kontexte erfasst hat), und prüfe das Ergebnis mit
`ois validate passport.dsse.json --trusted-key keys/`. In einer Pipeline lässt sich der Passport auch
keyless (ohne Schlüssel) signieren, zum Beispiel mit `actions/attest` auf GitHub. Siehe
[Bundles und Passports signieren](/de/sign/).
