# AI evaluation

Run on 2026-12-21 with chat model `qwen3:1.7b` and embedding model `nomic-embed-text`. Re-run on 2026-12-21 with identical scores (only timings moved). Reproduce with `docker compose exec -T backend python -m ai.eval.run`.

The policies and the questions were written by the same author on the same day. Treat the basic set as a smoke test, not as proof of accuracy. The fact check is a simple phrase match.

## Policy assistant: basic set

| Measure | Result |
|---|---|
| Right section retrieved | 20/20 (100%) |
| Covered questions answered | 20/20 (100%) |
| Answers citing the right section | 20/20 (100%) |
| Citations that point at the right section | 20/23 (87%) |
| Answers containing the expected fact | 20/20 (100%) |
| Uncovered questions declined | 10/10 (100%) |

No misses.

## Policy assistant: harder set

| Measure | Result |
|---|---|
| Right section retrieved | 4/4 (100%) |
| Covered questions answered | 3/4 (75%) |
| Answers citing the right section | 3/3 (100%) |
| Citations that point at the right section | 3/5 (60%) |
| Answers containing the expected fact | 3/3 (100%) |
| Uncovered questions declined | 5/6 (83%) |

| Missed question | Expected | What happened |
|---|---|---|
| Can we shrink a live server on a Tuesday afternoon? | rightsizing/Production safeguards | declined |
| How quickly must a high severity anomaly be resolved? | decline | cited anomaly-response/Response times: A high severity anomaly must be acknowledged within 1 working day. |

## Optimisation Agent

| Measure | Result |
|---|---|
| Tool calls made by the model itself | 23/30 (77%) |
| Runs where the model called every tool | 6/10 (60%) |
| Explanations with no unsupported number | 9/10 (90%) |
| Median seconds per recommendation | 21 |
| Slowest run, seconds | 30 |

The action and savings come from fixed rules, so these measures cover only the model's part. The number check finds invented figures, not figures used wrongly.

| Anomaly | Action | Tools the model called | Unsupported numbers |
|---|---|---|---|
| anom-08513634dbce | investigate | get_cost_drivers, get_resource_usage, search_policy | none |
| anom-1625e4a73718 | investigate | get_cost_drivers, get_resource_usage, search_policy | none |
| anom-26bc93baa13b | investigate | get_cost_drivers, get_resource_usage, search_policy | none |
| anom-3d7e1e222d2b | investigate | get_cost_drivers, get_resource_usage, search_policy | none |
| anom-6bf2acb645b5 | stop | get_cost_drivers | none |
| anom-7a855c44fa9a | investigate | get_cost_drivers, get_resource_usage, search_policy | none |
| anom-8c564411e5a7 | investigate | get_cost_drivers | none |
| anom-b0a95739ed03 | investigate | get_cost_drivers, get_resource_usage | none |
| anom-cb46dd073466 | investigate | get_cost_drivers | 1.14 |
| anom-deb29d09ea44 | investigate | get_cost_drivers, get_resource_usage, search_policy | none |

### Explanations

- **anom-08513634dbce:** The anomaly in the Azure Kubernetes Service for the data-platform team in production environment shows a cost deviation of $64.23, which is a one-off saving. The proposed action to investigate fits because the anomaly is medium severity, and the saving is not monthly but one-off, aligning with the policy requirements.
- **anom-1625e4a73718:** The anomaly in the AWS Lambda service for the `ml-platform` environment in November 2026 showed a medium severity cost deviation, with an actual cost of $2.56 versus an expected cost of $1.11. The proposed action of investigating the anomaly fits because the deviation is medium severity, and the estimated savings of $1.46 per day aligns with the one-off savings basis, which is appropriate for this type of anomaly.
- **anom-26bc93baa13b:** The anomaly in the AWS Lambda service for the staging environment is critical, with a z-score above 10, indicating a significant cost overage. The proposed action to investigate is appropriate because the cost discrepancy is substantial and aligns with the critical severity requirement. The estimated savings of $3.65 per day is based on the one-off savings basis, which is justified by preventing a repeat of the anomaly.
- **anom-3d7e1e222d2b:** The anomaly in the staging environment for Amazon S3 showed a critical cost deviation, with actual costs exceeding expected by $2.21. The proposed action to investigate fits because the anomaly is critical, and the savings are one-off, aligning with the policy requirements for resolution and cost adjustment.
- **anom-6bf2acb645b5:** The anomaly in the payments environment for Amazon ElastiCache was critical, with an actual cost of $2.06 versus an expected cost of $0.93. The proposed action to stop the current size, m5.xlarge, is justified because the estimated savings of $13.16 over a month aligns with the critical anomaly and the savings basis of idle capacity.
- **anom-7a855c44fa9a:** The anomaly in the Content Delivery Network (CDN) for the staging environment occurred on 2026-11-13, with an actual cost of $5.41 and an expected cost of $3.38, resulting in a high severity. The proposed action to investigate the anomaly is appropriate because the cost deviation is significant, and the anomaly response policy requires immediate attention. The estimated savings of $2.03 is based on a one-off cost increase, which is avoided when the anomaly is resolved.
- **anom-8c564411e5a7:** The anomaly in the Content Delivery Network (CDN) for the staging environment occurred on 2026-11-15, with an actual cost of $3.43 and an expected cost of $1.81. The proposed action to investigate the anomaly is appropriate because the anomaly is classified as medium severity, and the estimated savings of $1.62 per one-off instance aligns with the policy requirements for reviewing and addressing such anomalies.
- **anom-b0a95739ed03:** The anomaly in the Azure Storage service for the search-dev-storage-01 resource occurred on 2026-10-10, with an actual cost of $1.83 and an expected cost of $0.30, resulting in a critical anomaly. The proposed action of investigating the anomaly is appropriate because the cost anomaly is critical, and the savings basis indicates that the saving is one-off and not monthly. The estimated savings of $1.52 is based on the one-off cost anomaly, which is avoided when the cause is understood.
- **anom-cb46dd073466:** The anomaly in the staging environment for Amazon S3 showed a critical cost deviation, with actual costs exceeding expected by $1.14. The proposed action to investigate fits because the cost anomaly is critical, and the savings basis indicates a one-off saving that can be avoided by preventing repeat occurrences.
- **anom-deb29d09ea44:** The anomaly in DynamoDB for web-frontend in September 2026 had an actual cost of $22.26, which was 11.37 USD above the expected cost of $10.89. The proposed action of investigating the anomaly fits because the cost deviation is medium severity, and the savings period is one-off, indicating a one-time saving that can be avoided by preventing a repeat.

## Notes from reading the output

These were checked by hand and are not part of the generated tables. Rerunning the command overwrites them.

- **The one wrong answer:** asked how quickly a high anomaly must be *resolved*, the assistant answered with
  the time to *acknowledge* it. A cited answer can still answer a different question.
- **The one wrong refusal:** the reworded question about resizing on a Tuesday afternoon was declined.
- **Extra citations:** the assistant sometimes cites a second section that does not state the answer.
- **Explanations:** several are muddled. Some call a cost increase a "saving", describe a one-off figure as
  "per day", or say a policy needs "immediate attention" when it does not. Treat the explanation as a draft.
  The action, the amount and how it was calculated are shown separately and come from fixed rules.
- **Sample:** nine of the ten sampled anomalies led to "investigate", so stop and resize are barely covered
  by this run. They are covered by the unit tests.
