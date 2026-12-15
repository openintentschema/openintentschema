---
title: Nicht funktionale Kriterien messen
description: Halte Ergebnisse von k6 und JMeter als gemessene Evidence gegen das Ziel eines nicht funktionalen Kriteriums fest.
---

Ein nicht funktionales Kriterium, etwa eine Antwortzeit oder eine Fehlerquote, trägt ein messbares
`target` ([Intents schreiben und freigeben](/de/approve-intents/)). Es gilt nur dann als
abgedeckt, wenn Evidence einen Messwert trägt, der das Ziel erfüllt. `ois measure` nimmt diesen
Messwert aus einem Lasttest.
Die Befehle setzen voraus, dass `ois` installiert und `OIS_NAMESPACE` gesetzt ist
([Erste Schritte](/de/getting-started/#nächste-schritte)).

## 1. Dem Kriterium ein Ziel geben

```yaml
criteria:
  - key: AC-3
    notation: text
    kind: non-functional
    statement: 95 % of checkout requests answer within 500 ms
    target: {metric: responseTimeP95, operator: lte, value: 500, unit: ms}
```

`metric` ist dein eigener Name für den Wert; der Messwert in der Evidence trägt denselben Namen.
Gib das Intent wie jedes andere frei ([Intents schreiben und freigeben](/de/approve-intents/)), und
erfasse den Build, bevor der Lasttest läuft, wie bei jedem Test ([Tests mit Kriterien verknüpfen](/de/link-tests/#2-den-build-vor-dem-testlauf-erfassen)).

## 2. Den Lasttest mit einer Ergebnisdatei ausführen

| Werkzeug | Wie |
| --- | --- |
| k6 | `k6 run --summary-export=summary.json load/checkout.js`, oder ein `handleSummary`, das die Zusammenfassung als JSON schreibt |
| JMeter | `jmeter -n -t load/checkout.jmx -l results.jtl`, im voreingestellten CSV-Format |

## 3. Den Lauf aufzeichnen

```bash
ois measure summary.json --intent https://ois.acme.example/intents/INT-9@1 \
  --criterion "AC-3=http_req_duration:p(95)" \
  --test load/checkout.js --test-producer "$QE" \
  --subject "$BUILD" --written-from-intent
```

Nach einer Zeile pro geschriebenem Record meldet es:

```
ois measure: AC-3: responseTimeP95 5.98 ms, target lte 500 ms: pass
```

`--criterion` ordnet einem Kriterium einen Wert des Laufs zu, als `METRIC:STAT`, und lässt sich
wiederholen:

| Ergebnisse | Metriken | Statistiken |
| --- | --- | --- |
| k6 | jede Metrik der Zusammenfassung, mit Submetriken wie `http_req_duration{expected_response:true}` | wie in der Zusammenfassung: `avg`, `min`, `med`, `max`, `p(90)`, `p(95)`; `rate` und `count` |
| JMeter | `elapsed`, `Latency`, `Connect`, `IdleTime`, `bytes`, `sentBytes`; `samples` und `errors`; `{label:Checkout}` für einen Sampler | `avg`, `min`, `med`, `max`, `p(N)`; `count` und `rate` für `samples` (pro Sekunde) und `errors` (Anteil fehlgeschlagener Samples) |

- **Evidence** pro Kriterium, mit dem Wert als Messwert, benannt nach `metric` des Ziels, in `ms`
  für Zeiten, und mit der Statistik, die er ist: `p95` für `p(95)`, `mean` für `avg`, `p50` für
  `med`. Ihr Ergebnis ist `pass`, wenn der Wert das Ziel erfüllt, sonst `fail`. Eine Einheit
  in den Ergebnissen, die von der des Ziels abweicht, wird abgelehnt; ein Wert ohne Einheit, etwa
  eine Anzahl, wird so verglichen, wie er ist, mit einem Hinweis. Ordne deshalb jedem Kriterium eine Metrik der
  passenden Art zu.
- **Ein Test-Artefakt** für das Skript oder den Testplan aus `--test`, festgelegt durch seinen
  `sha256` und den Commit. Wie bei [`ois junit --intent`](/de/link-tests/#4-aus-dem-intent-abgeleitet)
  erklärt `--written-from-intent`, dass es aus den gemessenen Kriterien geschrieben wurde, und ein
  bereits festgehaltenes Test-Artefakt für dieselbe Datei wird wiederverwendet. Hat ein Agent
  das Skript geschrieben, gib mit `--test-model` jedes Modell an, auf dem er lief (Regel R19).
- **Der Zeitpunkt** der Evidence ist das Ende des letzten JMeter-Samples, oder bei k6, das keinen
  Zeitpunkt festhält, der Moment, in dem die Datei der Zusammenfassung geschrieben wurde.

Perzentile von JMeter-Ergebnissen werden zwischen den nächsten Rängen interpoliert, so wie k6 sie
berechnet. URLs, Antwortmeldungen und Thread-Namen werden nicht übernommen.

## 4. Die Bedingungen eines Ziels angeben

Eine Antwortzeit, die zehn Sekunden lang auf einem Laptop gemessen wurde, sagt wenig über die
Produktion. Ein Ziel kann die Bedingungen nennen, unter denen sein Wert zählt (Spezifikation
Abschnitt 4.2): die `statistic`, das `window`, über das gemessen wird, und das `environment`:

```yaml
    target: {metric: responseTime, statistic: p95, operator: lte, value: 500, unit: ms,
             window: PT10M, environment: production}
```

Evidence deckt das Kriterium dann nur mit einem Messwert derselben Statistik ab, über ein
mindestens gleich langes Fenster, aus derselben Umgebung. Ein Fenster ist eine Dauer nach ISO 8601
in Wochen, oder in Tagen, Stunden, Minuten und Sekunden, etwa `PT10M` oder `P1D`.

`ois measure` nimmt das Fenster aus den Ergebnissen, wo sie es nennen: vom ersten Sample bis zum
Ende des letzten bei JMeter, die Dauer des Laufs bei einem `handleSummary` von k6. Ein
`--summary-export` von k6 nennt keinen Zeitraum, und keine Ergebnisdatei sagt, wo der Test lief.
Gib beides an:

```bash
ois measure summary.json --intent https://ois.acme.example/intents/INT-9@1 \
  --criterion "AC-3=http_req_duration:p(95)" \
  --test load/checkout.js --test-producer "$QE" \
  --subject "$BUILD" --written-from-intent \
  --window PT15M --environment production
```

Ohne sie wird die Evidence trotzdem festgehalten, mit dem, was ihr fehlt:

```
ois measure: AC-3: responseTime 5.98 ms, target lte 500 ms: pass
ois measure: AC-3: the results name no period, the target asks for PT10M or longer (--window); the evidence does not cover the criterion
ois measure: AC-3: no environment named, the target asks for production (--environment); the evidence does not cover the criterion
```

und [`ois coverage`](/de/build-a-passport/#prüfen) nennt das Ziel, das sie nicht erfüllt:

```
https://ois.acme.example/intents/INT-9@1#AC-3  not covered
    https://ois.acme.example/evidence/AC-3-bf7870a4326b: no measure responseTime p95 lte 500 over PT10M or longer in production
```

Ein Wert einer anderen Statistik, als das Ziel verlangt, wird abgelehnt, wie eine andere Einheit:

```
ois measure: AC-3: http_req_duration:avg is mean, the target asks for p95
```
