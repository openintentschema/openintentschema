---
title: Referenz-Werkzeuge
description: Ein Befehl, ois, um OIS-Evidence entlang des Lieferzyklus festzuhalten und Records, Bundles und Quality Passports zu prüfen.
---

Die Referenz-Werkzeuge halten OIS-Evidence dort fest, wo sie entsteht, und prüfen sie gegen die
Spezifikation. Sie sind ein einziger Befehl, `ois`, Open Source unter Apache-2.0, auf PyPI als
[`ois-tools`](https://pypi.org/project/ois-tools/) und als Container-Image veröffentlicht; der
Quellcode liegt in [openintentschema/tools](https://github.com/openintentschema/tools).

## Entlang des Lieferzyklus

| Phase | Was festgehalten wird | Befehl | Anleitung |
| --- | --- | --- | --- |
| Anforderung | Intent mit Akzeptanzkriterien, seine Freigabe | `ois intent`, `ois intent from-gherkin` | [Intents schreiben und freigeben](/de/approve-intents/), [Gherkin](/de/gherkin-cucumber/) |
| Design | Design-Freigabe | `ois record decision --gate design-approval` | [Artefakte, Entscheidungen und Findings erfassen](/de/record/) |
| Implementierung | Code-Artefakt, der Kontext, den ein Agent bekommen hat, und die Modelle, auf denen er lief | `ois record artifact` | [Artefakte, Entscheidungen und Findings festhalten](/de/record/) |
| Test | Evidence pro Kriterium, Messwerte für nicht funktionale | `ois junit --intent`, `ois cucumber`, `ois measure`, `ois record evidence` | [Tests verknüpfen](/de/link-tests/), [Messen](/de/measure/), [Cucumber](/de/gherkin-cucumber/), [Erste Schritte](/de/getting-started/) |
| Merge | Merge-Entscheidung, von einer Person, einem Werkzeug oder einem Agenten mit Delegation | `ois record decision --gate merge`, `--gate delegation` | [Artefakte, Entscheidungen und Findings festhalten](/de/record/) |
| Release | Build, Release-Entscheidung, signierter Passport mit Intent-Abdeckung | `ois record`, `ois passport build --sign` | [Einen Quality Passport erstellen](/de/build-a-passport/), [Signieren](/de/sign/) |
| Betrieb | Findings, ihre Klassifizierung und Auflösung | `ois record finding`, `ois record supersede` | [Artefakte, Entscheidungen und Findings festhalten](/de/record/) |
| Prüfung durch andere | einen Passport prüfen und seine Abdeckung neu berechnen | `ois validate`, `ois coverage` | [Einen Quality Passport erstellen](/de/build-a-passport/#prüfen) |

`ois key`, `ois sign` und `ois trust` signieren und verifizieren unterwegs: DSSE mit deinen
eigenen Schlüsseln, oder schlüssellos über Sigstore, zum Beispiel mit GitHub Actions; siehe
[Bundles und Passports signieren](/de/sign/).

Die Werkzeuge halten fest und prüfen; sie setzen nichts durch. Ob ein Merge oder ein Release
blockiert wird, etwa unter einer Abdeckungsschwelle oder bei einem offenen kritischen Finding, ist
die Policy deiner Pipeline, die die Exit-Codes und Kennzahlen der Befehle auswertet.

## Installieren und ausführen

```bash
uvx --from ois-tools ois validate bundle.json    # run without installing
pip install ois-tools                            # or install; Python 3.13 or later
ois --help                                       # the commands
```

Die Werkzeuge folgen Version 0.3 der Spezifikation und lehnen Records einer anderen Version ab.
Records und Passports der Version 0.2 prüfst du mit den Releases 0.17 und 0.18, die der Version 0.1
mit den Releases vor 0.17: `uvx --from 'ois-tools<0.19' ois validate passport.json` oder `<0.17`.

Die Befehle funktionieren für Projekte in jeder Sprache: Sie lesen JSON, YAML, Testberichte und den
Git-Checkout, nicht den Code. Ohne Python nimmst du das Container-Image, das `ois` ausführt und
git enthält (linux/amd64 und linux/arm64):

```bash
docker run --rm --network none -v "$PWD:/work" --user "$(id -u):$(id -g)" \
  ghcr.io/openintentschema/ois-tools validate bundle.json
```

Zum Prüfen mit Node.js bringt das npm-Paket `ois-tools` dasselbe `ois validate` und
`ois coverage` mit; die Befehle, die Records schreiben, gibt es im Python-Paket
([Mit Node.js](#mit-nodejs)):

```bash
npx ois-tools validate bundle.json               # run without installing
npm install -g ois-tools                         # or install; Node.js 24 or later
```

In CI installiert `uses: openintentschema/tools/.github/actions/setup@v0.20.1` `ois` auf GitHub Actions, und
`.gitlab/ci/ois.gitlab-ci.yml` im Tools-Repository ist ein Template für GitLab CI; siehe
[Erste Schritte](/de/getting-started/#6-in-die-pipeline-einbauen).

Die Argumente nach dem Image-Namen gehen an `ois`. In einem CI-Job, der das Image als sein Image
verwendet, überschreibst du den Entrypoint (GitLab: `entrypoint: [""]`) und rufst `ois` im Script
auf. Jedes Image trägt eine signierte Build-Provenance und eine SBOM; prüf sie mit
`gh attestation verify oci://ghcr.io/openintentschema/ois-tools:<version> --owner openintentschema`.

Bis Version 0.5.0 hiess das Paket `ois-validator`, mit einem Befehl pro Werkzeug
(`ois-validator`, `ois-junit`, …).

## Offizielle Pakete

Die Werkzeuge erscheinen nur unter diesen Namen, jeweils gebaut und signiert von einem Workflow der
Organisation `openintentschema` auf GitHub (das npm-Paket ab Version 0.2.0):

| Paket | Registry | Gebaut in |
| --- | --- | --- |
| `ois-tools` für Python | [PyPI](https://pypi.org/project/ois-tools/) | [openintentschema/tools](https://github.com/openintentschema/tools) |
| `ois-tools` für Node.js | [npm](https://www.npmjs.com/package/ois-tools) | [openintentschema/tools-js](https://github.com/openintentschema/tools-js) |
| `ghcr.io/openintentschema/ois-tools` | GitHub Container Registry | [openintentschema/tools](https://github.com/openintentschema/tools) |

Ein Paket unter einem anderen Namen oder Scope gehört nicht zum Projekt, auch wenn
«openintentschema» in seinem Namen steht. So prüfst du, wo ein Download gebaut wurde:

```bash
uvx pypi-attestations@0.0.32 verify pypi --repository https://github.com/openintentschema/tools \
  pypi:ois_tools-0.20.1-py3-none-any.whl
npm audit signatures        # in a project that installed ois-tools
gh attestation verify oci://ghcr.io/openintentschema/ois-tools:0.20.1 --owner openintentschema
```

Der erste Befehl prüft die Attestierung von PyPI und schlägt für ein anderswo gebautes Paket fehl;
der zweite prüft die Herkunft, die npm festgehalten hat; der dritte die Build-Herkunft des Images.
`gh` verlangt ein Login (`gh auth login`), obwohl die Attestierung öffentlich ist. Ohne
GitHub-Konto prüft cosign dieselbe Attestierung und nennt den Workflow, der das Image gebaut hat:

```bash
cosign verify-attestation --type https://slsa.dev/provenance/v1 \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity-regexp '^https://github\.com/openintentschema/tools/\.github/workflows/release\.yml@refs/tags/v' \
  ghcr.io/openintentschema/ois-tools:0.20.1
```

### Der Passport eines Release

Beide Pakete halten ihre eigenen Releases fest, für Python ab 0.19.1 und für Node.js ab 0.6.1. Jeder
GitHub-Release ([Python](https://github.com/openintentschema/tools/releases),
[Node.js](https://github.com/openintentschema/tools-js/releases)) enthält das Paket, wie es auf PyPI
oder npm liegt, `SHA256SUMS` und einen signierten Quality Passport. Der Text des Releases zeigt, was
im Passport steht: wer was gemacht hat und jede Anforderung mit ihrem Ergebnis. Er ist ein Beispiel
aus einer echten Pipeline und ein weiterer Weg, einen Download zu prüfen, hier das Wheel:

```bash
version=0.20.1
release=https://github.com/openintentschema/tools/releases/download/v$version
workflow=https://github.com/openintentschema/tools/.github/workflows/release.yml@refs/tags/v$version
curl -LO $release/ois_tools-$version-py3-none-any.whl
curl -LO $release/ois-tools-$version.passport.sigstore.json
uvx --from 'ois-tools[sigstore]' ois trust update --output trusted_root.json
uvx --from 'ois-tools[sigstore]' ois validate ois-tools-$version.passport.sigstore.json \
  --trusted-root trusted_root.json \
  --signer "https://token.actions.githubusercontent.com=$workflow" \
  --artifact ois_tools-$version-py3-none-any.whl
```

```
ois-tools-0.20.1.passport.sigstore.json: signed by https://github.com/openintentschema/tools/.github/workflows/release.yml@refs/tags/v0.20.1 (https://token.actions.githubusercontent.com)
ois-tools-0.20.1.passport.sigstore.json: conforms
```

Der Exit-Code ist nur 0, wenn der Passport der Spezifikation entspricht, wenn ihn der
Release-Workflow der Werkzeuge beim Tag dieser Version signiert hat und wenn er diese Datei nennt.
Ohne `--signer` gilt jede gültige Signatur, egal von wem. Ein Programm sollte nicht als einziges für
sich selbst bürgen, darum prüft [cosign](https://docs.sigstore.dev/cosign/) 3 oder neuer, aus einem
anderen Projekt, Signierer und Datei unabhängig davon und antwortet `Verified OK`:

```bash
cosign verify-blob-attestation ois_tools-$version-py3-none-any.whl \
  --bundle ois-tools-$version.passport.sigstore.json \
  --type https://openintentschema.io/passport/v0.3 \
  --certificate-identity $workflow \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

Dasselbe für das npm-Paket, das ein anderes Repository signiert:

```bash
version=0.7.1
workflow=https://github.com/openintentschema/tools-js/.github/workflows/release.yml@refs/tags/v$version
npm pack ois-tools@$version
curl -LO https://github.com/openintentschema/tools-js/releases/download/v$version/ois-tools-$version.passport.sigstore.json
npx ois-tools validate ois-tools-$version.passport.sigstore.json \
  --trusted-root trusted_root.json \
  --signer "https://token.actions.githubusercontent.com=$workflow" \
  --artifact ois-tools-$version.tgz
```

Bei 0.20.1 sagt der Passport aus:

| Was | Wer | Record |
| --- | --- | --- |
| 22 Kriterien für den Validator, eines pro Regel und eines für ein konformes Dokument | geschrieben von einem Agenten, freigegeben vom Maintainer | Intent und `intent-approval` |
| Code und Konformitätstests | derselbe Agent, mit den beteiligten Modellen | Artefakte der Art `code` und `test` |
| Wheel, sdist und `SHA256SUMS` | der Release-Workflow | Artefakte der Art `build` |
| Die Tests gegen das Wheel sind bestanden, für jedes Kriterium | der Release-Workflow | 22 Evidence-Records |
| Dieser Build darf veröffentlicht werden | der Maintainer, indem er den Job freigibt, der auf PyPI veröffentlicht | `release`-Entscheid |

Die Intent Coverage ist 0, obwohl jeder Test bestanden ist. Für jedes Kriterium, hier das erste:

```bash
uvx --from 'ois-tools[sigstore]' ois coverage ois-tools-$version.passport.sigstore.json --trusted-root trusted_root.json
```

```
https://openintentschema.io/records/tools/intents/validator@1#R1  not covered
    https://openintentschema.io/records/tools/evidence/R1-bf2ca43cc2ee: derivedFrom is unknown
```

`derivedFrom` wäre `intent`, wenn jemand anderes als der Autor des Codes die Tests geschrieben hätte,
und zwar nur aus den Kriterien. Hier hat ein Agent beides geschrieben, darum steht im Passport
`unknown`, und die [Referenzmethode](/de/methods/basic-intent-coverage/v0.3/) zählt kein Ergebnis als
unabhängig.

### Ein Paket melden

Melde ein Paket, das sich als Teil des Projekts ausgibt, vertraulich, wie es die
[Sicherheitsrichtlinie](https://github.com/openintentschema/tools/security/policy) beschreibt.

## Validieren

```bash
ois validate bundle.json passport.json
ois validate --format json finding.json
ois validate --format sarif passport.json > ois.sarif   # for GitHub code scanning and IDEs
```

Jede Datei enthält ein JSON-Dokument: einen einzelnen Record, ein Bundle oder einen Passport als
in-toto Statement v1. Exit-Code 0 heisst, dass jede Datei konform ist, 1 heisst mindestens eine
violation, 2 heisst, dass eine Datei nicht gelesen werden konnte. Meldungen zeigen auf das
betroffene Feld:

```
same-producer.json: violation [R5] $.records[14].derivedFrom: test and subject are both produced by https://ois.acme.example/actors/dev-agent
```

| Level | Bedeutung | Regeln |
| --- | --- | --- |
| violation | Ein MUST ist verletzt; die Eingabe ist nicht konform. | das Schema, die Signatur, R1–R5, R10, R11, R14–R21 |
| warning | Eine Regel verlangt eine Meldung; die Eingabe ist trotzdem konform. | die Signatur (Schlüssel oder Vertrauenswurzel nicht vertrauenswürdig), R8, R12, R13 |
| info | Ein SHOULD wird nicht befolgt, oder ein deklarierter Wert liess sich nicht prüfen (R21). | R1, R9, R15, R18, R20, R21 |

Profile fügen Regeln hinzu: `ois validate` prüft [regulated/v0.3](/de/profiles/regulated/v0.3/)
(Regeln `regulated/P1` bis `regulated/P4`) und [autonomy/v0.2](/de/profiles/autonomy/v0.2/) (Regel
`autonomy/A1`), wenn ein Record sie aufführt, oder mit `--profile regulated/v0.3`. Mit
`--profile autonomy/v0.2` verlangt wird die Autonomiestufe von jedem Agenten, nicht nur von denen,
die das Profil aufführen.

Ein signiertes Dokument wird mit den öffentlichen Schlüsseln verifiziert, die als `--trusted-key` übergeben
werden, ein Sigstore-Bundle gegen die Vertrauenswurzeln, die als `--trusted-root` übergeben
werden; ein festgehaltener Kontext gilt als bestätigt, wenn der Actor, der ihn festgehalten hat,
signiert hat (R12). Jeder verifizierte Signierer wird angezeigt. `--signer` sagt, wer signiert haben
muss, und `--artifact`, um welche Datei es im Passport gehen muss; was nicht erfüllt ist, ergibt
Exit-Code 1 und ist keine violation. Siehe [Bundles und Passports signieren](/de/sign/#4-verifizieren).


### Mit Node.js

Eine zweite Implementierung des Validators und von `ois coverage`, für Node.js 24 oder neuer, ist
auf npm als
[`ois-tools`](https://www.npmjs.com/package/ois-tools) veröffentlicht; der Quellcode liegt in
[openintentschema/tools-js](https://github.com/openintentschema/tools-js). Sie prüft dasselbe:
Appendix B, R1 bis R5 und R8 bis R21, die Profile `regulated/v0.3` und `autonomy/v0.2`, DSSE- und
keyless Sigstore-Signaturen, mit denselben Optionen, Meldungen und Exit-Codes; Version 0.3 der
Spezifikation ab Release 0.6.0, Version 0.2 in Release 0.5. Sie liest JSON;
YAML-Entwürfe von Intents liest nur das Python-Paket:

```bash
npx ois-tools validate passport.json --trusted-root trusted_root.json
npx ois-tools coverage passport.json --format markdown
npm install -g ois-tools    # then: ois validate passport.json
```

Beide Implementierungen bestehen jede Conformance-Fixture der Spezifikation und berechnen dieselbe
Abdeckung. In JavaScript sind sie auch eine Bibliothek: `import { validate, passportCoverage }
from 'ois-tools'`.

## Deine eigene Implementierung testen

Ein Validator ist konform, wenn er für jede Fixture genau das meldet, was die
[Konformitäts-Testsuite](/de/conformance/) erwartet. `ois validate` führt in seinen Tests die
gesamte Suite aus; jede andere Implementierung kann dieselben Fixtures und dasselbe Manifest
verwenden.
