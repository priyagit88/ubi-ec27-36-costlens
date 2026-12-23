# ADR 0004: Rolling same-day-type baseline for anomaly detection

**Status:** Accepted, December 2026 · **Requirements:** FR-M04, AC-02

## Context

The detector runs on Gold `daily_team_cost` and must find the 20 planted spikes with at least 80% recall.
Series vary from cents to hundreds of dollars a day, and non-production spend roughly halves at weekends.
FR-M04 names "z-score or rolling baseline". Every flag must be explainable to a team lead.

## Options

| Option | For | Against |
|---|---|---|
| A. Global z-score per series | Simplest | One spike inflates the series' own mean and deviation; weekends look like drops and Mondays like spikes |
| B. ML: Isolation Forest, Prophet or seasonal decomposition | Learns seasonality, multivariate | Needs tuning and more history than 90 days gives per series; hard to explain "why"; adds dependencies; no labelled real data to train on |
| C. Rolling baseline of the previous 14 same-day-type days, with three thresholds | Explainable in one sentence; seasonality handled by comparing weekdays with weekdays; no training | Fixed thresholds; needs at least 4 earlier days, so the first days of a series cannot be scored |

## Decision

Option C. For each provider, team, environment and service, a day is flagged when all three hold:
z >= 3 against the previous 14 same-day-type days (today excluded), the excess is at least 50% of the
mean, and at least $0.25. Severity is medium for z 3 to 5, high for 5 to 10 and critical above 10.

## Consequences

- Measured: recall 90% (18 of 20 planted anomalies) and precision 100% on the seeded data, above the 80%
  target. 35 anomalies are flagged in total; the evaluate stage reports both numbers on every run.
- Every anomaly stores actual, expected, standard deviation, delta and z, so the screen and the agent
  can explain it without extra computation.
- The two misses (aws-anom-04 and aws-anom-09) were 3.7x and 4.6x spikes on one resource inside a
  series of several resources. At the series level the day's cost rose only about 10% and 40%, below the
  50% rule. Scoring each resource separately would catch them, at the cost of many more series and
  more noise. This is listed as future work.
- The thresholds are constants in `pipelines/anomalies.py`, not learned. With real data and labels, an
  ML detector could be compared against this baseline.
