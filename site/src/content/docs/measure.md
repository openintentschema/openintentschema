---
title: Measure non-functional criteria
description: Record k6 and JMeter results as measured evidence against the target of a non-functional criterion.
---

A non-functional criterion, such as a response time or an error rate, carries a measurable
`target` ([Write and approve intents](/approve-intents/)). It counts as covered only when evidence
carries a measure that meets the target. `ois measure` takes that measure from a load test run.
The commands assume `ois` is installed and `OIS_NAMESPACE` is set
([Getting started](/getting-started/#next-steps)).

## 1. Give the criterion a target

```yaml
criteria:
  - key: AC-3
    notation: text
    kind: non-functional
    statement: 95 % of checkout requests answer within 500 ms
    target: {metric: responseTimeP95, operator: lte, value: 500, unit: ms}
```

`metric` is your own name for the value; the measure in the evidence carries the same name.
Approve the intent as any other ([Write and approve intents](/approve-intents/)), and record the
build before the load test runs, as for any test ([Link tests to criteria](/link-tests/#2-record-the-build-before-the-tests-run)).

## 2. Run the load test with a result file

| Tool | How |
| --- | --- |
| k6 | `k6 run --summary-export=summary.json load/checkout.js`, or a `handleSummary` that writes the summary as JSON |
| JMeter | `jmeter -n -t load/checkout.jmx -l results.jtl`, with the default CSV format |

## 3. Record the run

```bash
ois measure summary.json --intent https://ois.acme.example/intents/INT-9@1 \
  --criterion "AC-3=http_req_duration:p(95)" \
  --test load/checkout.js --test-producer "$QE" \
  --subject "$BUILD" --written-from-intent
```

After one line per record it writes, it reports:

```
ois measure: AC-3: responseTimeP95 5.98 ms, target lte 500 ms: pass
```

`--criterion` maps a criterion to a value of the run, as `METRIC:STAT`, and can be repeated:

| Results | Metrics | Statistics |
| --- | --- | --- |
| k6 | every metric of the summary, with submetrics such as `http_req_duration{expected_response:true}` | as in the summary: `avg`, `min`, `med`, `max`, `p(90)`, `p(95)`; `rate` and `count` |
| JMeter | `elapsed`, `Latency`, `Connect`, `IdleTime`, `bytes`, `sentBytes`; `samples` and `errors`; `{label:Checkout}` for one sampler | `avg`, `min`, `med`, `max`, `p(N)`; `count` and `rate` for `samples` (per second) and `errors` (share of failed samples) |

- **Evidence** per criterion, with the value as a measure named after the target's `metric`, in
  `ms` for times, and with the statistic it is: `p95` for `p(95)`, `mean` for `avg`, `p50` for
  `med`. Its result is `pass` when the value meets the target, otherwise `fail`. A unit
  the results state that differs from the target's is refused; a value without a unit, such as a
  count, is compared as it is, with a note, so map each criterion to a metric of the right kind.
- **A test artifact** for the script or plan given with `--test`, pinned by its `sha256` and
  commit. As with [`ois junit --intent`](/link-tests/#4-derived-from-the-intent),
  `--written-from-intent` declares that it was written from the criteria it measures, and a test
  artifact already recorded for the same file is reused. If an agent wrote the script, add
  `--test-model` for each model it ran on (rule R19).
- **The time** of the evidence is the end of the last JMeter sample, or for k6, which records no
  time, when the summary file was written.

Percentiles of JMeter results are interpolated between the closest ranks, as k6 computes them.
URLs, response messages and thread names are not copied.

## 4. State the conditions of a target

A response time measured for ten seconds on a laptop says little about production. A target can
state the conditions under which its value counts (specification section 4.2): the `statistic`,
the `window` it is measured over, and the `environment`:

```yaml
    target: {metric: responseTime, statistic: p95, operator: lte, value: 500, unit: ms,
             window: PT10M, environment: production}
```

Evidence then covers the criterion only with a measure of the same statistic, over a window at
least as long, from the same environment. A window is an ISO 8601 duration in weeks, or in days,
hours, minutes and seconds, such as `PT10M` or `P1D`.

`ois measure` takes the window from the results where they name it: from the first sample to the
end of the last for JMeter, the duration of the run for a k6 `handleSummary`. A k6
`--summary-export` names no period, and no result file says where the test ran. State both:

```bash
ois measure summary.json --intent https://ois.acme.example/intents/INT-9@1 \
  --criterion "AC-3=http_req_duration:p(95)" \
  --test load/checkout.js --test-producer "$QE" \
  --subject "$BUILD" --written-from-intent \
  --window PT15M --environment production
```

Without them, the evidence is still recorded, with what it lacks:

```
ois measure: AC-3: responseTime 5.98 ms, target lte 500 ms: pass
ois measure: AC-3: the results name no period, the target asks for PT10M or longer (--window); the evidence does not cover the criterion
ois measure: AC-3: no environment named, the target asks for production (--environment); the evidence does not cover the criterion
```

and [`ois coverage`](/build-a-passport/#check-it) names the target it does not meet:

```
https://ois.acme.example/intents/INT-9@1#AC-3  not covered
    https://ois.acme.example/evidence/AC-3-bf7870a4326b: no measure responseTime p95 lte 500 over PT10M or longer in production
```

A value of another statistic than the target asks for is refused, as another unit is:

```
ois measure: AC-3: http_req_duration:avg is mean, the target asks for p95
```
