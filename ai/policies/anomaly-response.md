# Cost Anomaly Response Policy

## What counts as an anomaly
A day is flagged when its cost is at least 3 standard deviations above the recent baseline, at least 50
percent above the expected cost, and at least 0.25 US dollars above it. The baseline uses the previous 14
comparable days.

## Severity levels
A z-score from 3 up to 5 is medium severity. A z-score from 5 up to 10 is high severity. A z-score above 10
is critical severity.

## Response times
Critical anomalies must be acknowledged within 4 hours. High anomalies must be acknowledged within 1
working day. Medium anomalies must be reviewed within 3 working days.

## Closing an anomaly
An anomaly is marked resolved only when the cause is understood and the cost is back to the baseline, or the
higher cost is accepted as planned. The reviewer records the cause in the anomaly note.
