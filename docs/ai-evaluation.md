# AI evaluation

Run on 2026-12-29 with chat model `qwen3:1.7b` and embedding model `nomic-embed-text`. Reproduce with `docker compose exec -T backend python -m ai.eval.run`.

The policies and the questions were written by the same author on the same day. Treat the basic set as a smoke test, not as proof of accuracy. The fact check is a simple phrase match.

## Policy assistant: the assignment's example questions

| Measure | Result |
|---|---|
| Right section retrieved | 3/3 (100%) |
| Covered questions answered | 3/3 (100%) |
| Answers citing the right section | 3/3 (100%) |
| Citations that point at the right section | 3/3 (100%) |
| Answers containing the expected fact | 3/3 (100%) |
| Uncovered questions declined | 0/0 |

No misses.

## Policy assistant: basic set

| Measure | Result |
|---|---|
| Right section retrieved | 21/21 (100%) |
| Covered questions answered | 20/21 (95%) |
| Answers citing the right section | 19/20 (95%) |
| Citations that point at the right section | 19/20 (95%) |
| Answers containing the expected fact | 20/20 (100%) |
| Uncovered questions declined | 10/10 (100%) |

| Missed question | Expected | What happened |
|---|---|---|
| Are untagged production resources stopped automatically? | tagging/Untagged resources | declined |
| Should an idle resource be deleted right away? | idle-resources/Deleting stopped resources | cited idle-resources/Stopping idle resources: No, an idle resource should not be deleted right away. According to the policy, an idle resource is stopped as soon as its team lead approves the recommendation, and a snapshot or backup is taken before stopping a database. The policy explicitly states that idle resources are stopped, not deleted, and that deletion is only allowed after 30 days of inactivity. Therefore, an idle resource should not be deleted immediately. |

## Policy assistant: harder set

| Measure | Result |
|---|---|
| Right section retrieved | 4/4 (100%) |
| Covered questions answered | 3/4 (75%) |
| Answers citing the right section | 3/3 (100%) |
| Citations that point at the right section | 3/3 (100%) |
| Answers containing the expected fact | 3/3 (100%) |
| Uncovered questions declined | 6/6 (100%) |

| Missed question | Expected | What happened |
|---|---|---|
| Can we shrink a live server on a Tuesday afternoon? | rightsizing/Production safeguards | declined |

## Optimisation Agent

| Measure | Result |
|---|---|
| Recommendations citing at least 1 policy section | 10/10 (100%) |
| Tool calls made by the model itself | 37/40 (92%) |
| Runs where the model called every tool | 9/10 (90%) |
| Explanations with no unsupported number | 10/10 (100%) |
| Median seconds per recommendation | 28 |
| Slowest run, seconds | 32 |

The action and savings come from fixed rules, so these measures cover only the model's part. The number check finds invented figures, not figures used wrongly.

| Anomaly | Action | Tools the model called | Policy sections cited | Stopped by | Unsupported numbers |
|---|---|---|---|---|---|
| anom-08513634dbce | investigate | get_anomaly | 2 | model_done | none |
| anom-1625e4a73718 | investigate | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |
| anom-26bc93baa13b | investigate | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |
| anom-3d7e1e222d2b | investigate | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |
| anom-6bf2acb645b5 | stop | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |
| anom-7a855c44fa9a | investigate | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |
| anom-8c564411e5a7 | investigate | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |
| anom-b0a95739ed03 | investigate | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |
| anom-cb46dd073466 | investigate | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |
| anom-deb29d09ea44 | investigate | estimate_savings, get_anomaly, get_resource_usage, search_policy | 2 | model_done | none |

### Explanations

- **anom-08513634dbce:** The anomaly in Azure Kubernetes Service for the data-platform team in production environment showed a cost deviation of $64.23, which is estimated as a one-off saving. The proposed action fits because the anomaly is medium severity, and the savings are calculated based on the one-day cost above expected, which is avoided by preventing a repeat. The savings are not monthly, so the action is appropriate for this specific case.
- **anom-1625e4a73718:** The anomaly occurred in the ml-platform dev environment on 2026-11-05, with an actual cost of $2.56 and an expected cost of $1.11. The proposed action to investigate the anomaly is appropriate because the cost driver for the resource shows a one-day spike above expected, and the savings basis indicates that preventing a repeat would avoid the one-day cost.
- **anom-26bc93baa13b:** The anomaly occurred in the ml-platform staging environment on 2026-11-17, with a cost deviation of $3.65 above the expected $3.42. The proposed action to investigate is appropriate because the cost driver indicates a spike in usage, and the savings period is one-off, meaning the saving is not monthly.
- **anom-3d7e1e222d2b:** The anomaly occurred in the staging environment for the web-frontend team, with a critical severity rating. The proposed action of investigating the anomaly is justified because the actual cost was higher than the expected cost, and the savings basis indicates that a one-off saving of $2.21 can be achieved by preventing a repeat of the issue.
- **anom-6bf2acb645b5:** The anomaly in the payments service for AWS ElastiCache in development environment showed a cost deviation of 3 standard deviations above the baseline, meeting the criteria for a critical anomaly. The proposed action to stop the larger cache instance is justified because it results in an estimated monthly savings of $13.16, based on the current CPU usage and normal cost.
- **anom-7a855c44fa9a:** The anomaly occurred in the staging environment for the Content Delivery Network service on 2026-11-13, with an actual cost of $5.41 and an expected cost of $3.38. The proposed action of investigating the anomaly fits because the cost was above the expected cost by $2.03, and the savings period is one-off, indicating a one-day cost above expectation that can be avoided by preventing a repeat.
- **anom-8c564411e5a7:** The anomaly occurred in the staging environment for the Content Delivery Network service on 2026-11-15, with an actual cost of $3.43 and an expected cost of $1.81. The proposed action of investigating the anomaly fits because the cost was above the expected value by $1.62, and the savings period is one-off, indicating a one-day cost saving that is not monthly.
- **anom-b0a95739ed03:** The anomaly occurred in the "search" team in the development environment for Azure Storage, with an actual cost of $1.83 and an expected cost of $0.30. The cost driver showed a significant deviation, exceeding the threshold set by the policy. The proposed action of investigating fits because the anomaly is critical, and the savings are one-off, aligning with the policy's requirement to resolve the anomaly when the cause is understood.
- **anom-cb46dd073466:** The anomaly in the staging environment for Amazon S3 storage occurred on 2026-11-21, with an actual cost of $2.31 and an expected cost of $1.17. The proposed action to investigate the anomaly is appropriate because the cost was significantly above the expected value, and the anomaly response policy indicates a need for further analysis. The proposed action fits because it aligns with the policy requirements and aims to address the cost deviation.
- **anom-deb29d09ea44:** The anomaly in the DynamoDB service for the web-frontend team in production showed a significant cost overage, with an estimated savings of $11.37 per day. The proposed action of investigating the anomaly fits because the savings are not monthly and are based on a one-off occurrence, not a recurring pattern.
