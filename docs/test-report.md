# CostLens test report

Tested on 21 December 2026 against commit `afe7318` (branch `optimisation-agent`).

## Update, 29 December 2026

Re-tested after the AC-12 fix (commit `f05f863`, merged into `main` as `cc9d30b`). Where this section differs
from the ones below, this section wins.

| Check | Result |
|---|---|
| Python, in a `python:3.12-slim` container like CI | ruff clean; 365 tests passed, none skipped; 95.9% line coverage |
| Frontend | oxlint 0 errors and 3 warnings (`ToolResult.jsx` exports helpers next to a component); 112 tests in 23 files passed; 84% lines, 79% branches; build succeeds |
| CI on GitHub | Green on `main` `cc9d30b` |
| gitleaks, full history | 47 commits scanned, no leaks |
| AI evaluation, 44 questions and 10 agent runs | 16 of 16 unanswerable questions declined (was 15 of 16); 26 of 28 covered questions answered with the expected fact (unchanged); 10 of 10 agent drafts cite a policy; median 28 s per draft |

- **Fixed.** "How quickly must a high severity anomaly be resolved?" is now declined. Before, the assistant
  gave the time to acknowledge it.
- **Still declined by mistake.** "Are untagged production resources stopped automatically?" and "Can we
  shrink a live server on a Tuesday afternoon?"
- **One loose citation.** "Should an idle resource be deleted right away?" is answered correctly but cites
  the section on stopping idle resources instead of the one on deleting them.

Full results are in [ai-evaluation.md](ai-evaluation.md).

## Update, 22 December 2026

Re-tested after the second round of work. The sections below are the first round; where they differ,
this section wins.

**Defects D1 to D4 are fixed and re-tested.**

- D1: Docker now checks `/health/ready`, which needs only the database. With Ollama stopped, `/health`
  answers in 1.5 seconds with `"status":"degraded","ai":"down"`, `/health/ready` stays 200 and the
  backend stays healthy.
- D2: After 5 wrong passwords for one email and address within 60 seconds, login answers 429 with
  `Retry-After`.
- D3: With `APP_ENV=production` the app refuses to start on the placeholder secret. In development it
  logs a warning.
- D4: nginx and the API send frame, content type, referrer and content security headers.

**New work, all tested.**

| Area | Result |
|---|---|
| Automated tests | 349 Python (96% coverage) and 94 frontend (91% lines), ruff, oxlint, tsc and build clean |
| Real FOCUS file, FinOps Foundation sample, 100,000 rows, AWS, Azure, Oracle, Google Cloud | Imported in 36 seconds including the database load. All 100,000 rows loaded, totals match the file to the cent per provider, 32 quality checks with 0 failures and 6 expected warnings (credits and untagged rows) |
| S3 storage | The same pipeline runs on S3. Checked with moto in the tests and with MinIO in Docker: 100,000 synthetic rows in 25 seconds, recall 90%, same totals as local storage |
| Lambda handler | Run in AWS's Lambda image with its emulator. An S3 upload event for the FOCUS file ran the whole pipeline in 41 seconds |
| Agent with four tools that take arguments | Real model, 10 runs: 10 of 10 cite a policy section (AC-05), the model made 37 of 40 tool calls itself, every run stores its full step trace |
| Optimisation and Approvals pages, role-aware menu | 34 of 34 browser checks at 1280 and 375 pixels, no console or API errors, no sideways scrolling |
| FR-S01 commitment simulation, FR-S02 Slack preview | API and browser checks pass. Viewers and leads see only their team |

**Nothing ran on real AWS.** No AWS account was used. S3 was tested with moto and MinIO, Lambda with
AWS's own emulator image.

**One defect found and fixed during this round.** The Approvals page went blank for a team lead whose
queue held recommendations drafted before the step trace existed. Fixed, with a test for the old format.

## 1. Summary

CostLens works. Every feature in the README runs, the numbers reconcile to the raw bills, and the
approval rule is enforced by the server. I found two defects worth fixing before you submit, plus a
handful of smaller items and some missing documentation.

| | |
|---|---|
| Checks recorded | 269 |
| Passed | 263 |
| Real failures | 2 |
| Mistakes in my own tests, found and re-checked | 4 (explained in section 8) |
| Existing automated tests | 304 Python and 80 frontend, all passing |
| Code coverage | 96% Python, 91% frontend (gate is 60%) |

**Fix before submitting**

1. The backend is marked unhealthy by Docker whenever the AI server is unreachable. It then blocks the
   data pipeline from starting on a machine where the AI server is slow or missing (D1).
2. Logins are not rate limited. Fifteen wrong passwords in a row were all answered normally (D2).

**What the AI features can and cannot do.** The assistant answered 20 of 20 basic questions correctly and
declined 10 of 10 uncovered ones. On harder wordings it missed 2 of 10. The agent's explanations are
often muddled, so the screen labels them as AI-written. The action and the saving come from fixed rules
and were verified independently.

## 2. Scope and method

**What I tested against.** The assignment document is not on this machine or in the repository. I used
the README's feature list, the requirement IDs cited in the code (AC-01, AC-02, AC-03, AC-08, AC-09,
AC-14, FR-M01 to FR-M04, FR-G01) and the extra features we added. If the assignment has other
requirements, they are not covered here.

**Environment.** Windows 11, Docker Desktop with 7.6 GB of memory, CPU only. The stack ran on ports 8088
(web app), 8000 (API) and 5433 (database), because this machine already uses 8080 and 5432. Models:
`qwen3:1.7b` and `nomic-embed-text`.

**How.** Six layers, from the code outward:

1. Existing automated tests, lint and build.
2. Data checks: raw bill files compared with what the database and API report.
3. API checks with real logins for all roles.
4. A real browser (Edge, headless) driving every page as three roles, at desktop and phone width.
5. The AI features against the real local model.
6. Failure, repeat-run and fresh-install tests, plus accessibility, performance and security checks.

**Care taken with your data.** I did not run destructive statements on the live database. Audit-log
immutability is proven by the existing tests on a throwaway database. The live checks left one extra
executed recommendation and a few extra audit rows from my tests in your local database.

## 3. README features

| Feature in README | Result | Evidence |
|---|---|---|
| 1. Synthetic billing for two clouds, 90 days, 50,000 rows each, planted anomalies | Pass | Both files have exactly 50,000 rows and 90 days. 20 planted anomalies. About 5% of AWS rows are untagged. |
| 2. Bronze, Silver, Gold pipeline with FOCUS mapping and quality checks | Pass | 100,000 Silver rows, none lost. 16 of 16 quality checks pass. A rerun gives identical totals. |
| 2. Anomaly detection | Pass | 18 of 20 planted anomalies found, precision 100%. Needs 80%. |
| 3. Dashboard with filters, budget vs actual, forecast, untagged cost | Pass | Every breakdown sums to the total. The forecast matches an independent calculation to the cent. |
| 4. Policy assistant that cites sources and declines | Pass with limits | See section 6. |
| 5. Optimisation Agent that explains an anomaly and drafts savings | Pass with limits | See section 6. |
| 6. Team-lead approval enforced by the server, with audit log | Pass | 31 checks on the rules, audit log and concurrency, all pass. See section 5. |

## 4. Requirement IDs cited in the code

| ID | Requirement | Result |
|---|---|---|
| FR-M01 | 50,000 rows for each of two providers | Pass |
| FR-M02 | Both formats mapped to FOCUS columns | Pass. All 14 required columns have no nulls. |
| FR-M03 | Gold daily cost per team, environment, service | Pass. Totals equal the raw bills for every provider, team and date range tried. |
| FR-M04 | Anomaly detection | Pass |
| FR-G01 | Untagged cost report | Pass. The report equals the untagged raw rows. |
| AC-01 | All required columns populated, zero null billed cost | Pass |
| AC-02 | Detector recall at least 80% | Pass. Recall is 90%. |
| AC-03 | Dashboard totals reconcile to the raw bill | Pass. Checked by provider, team, date range and cost measure. |
| AC-08 | CI runs on every push and pull request | Not run. The workflow parses and defines the right jobs, but I cannot run GitHub Actions from here. |
| AC-09 | Coverage gate of 60% | Pass. 96% Python and 91% frontend. |
| AC-14 | Secret scan | Partly. The gitleaks job exists but did not run. My own pattern scan of files and history found nothing. |

## 5. Results by area

| Area | Checks | Passed | Failed | Re-checked |
|---|---|---|---|---|
| Static and unit test runs | 5 | 5 | 0 | 0 |
| Data and reconciliation | 32 | 32 | 0 | 0 |
| Authentication and roles | 24 | 23 | 1 | 0 |
| API behaviour, paging, search, security, web server | 35 | 35 | 0 | 0 |
| Budgets and forecast | 9 | 7 | 0 | 2 |
| AI assistant and agent | 30 | 30 | 0 | 0 |
| Approvals, audit and concurrency | 31 | 31 | 0 | 0 |
| Browser walkthrough (four roles, desktop and phone) | 63 | 61 | 0 | 2 |
| Accessibility (axe engine) | 9 | 9 | 0 | 0 |
| Performance | 10 | 10 | 0 | 0 |
| Failure and recovery | 12 | 12 | 0 | 0 |
| Repeat-run of the pipeline | 5 | 5 | 0 | 0 |
| Deployment (containers, Docker health) | 4 | 3 | 1 | 0 |
| **Total** | **269** | **263** | **2** | **4** |

The fresh-install test (section 5) was done by hand and is not in these counts.

**Approval rule, checked in detail.**

- Only the owning team's lead can approve or reject. FinOps and admin get 403. Another team's lead
  gets 404, so they cannot even confirm the item exists.
- Execution before approval is refused with 409 for every role, including the owning lead.
- A decided item cannot be decided again. A rejected item can never run. A new draft is allowed after a
  rejection.
- Two simultaneous requests for the same anomaly produce exactly one open recommendation.
- The audit log shows created, approved and executed in order, with the right person on each row, and
  marks execution as simulated.
- The same approval flow works in the browser: approve, then carry out.

**Other behaviour confirmed.**

- Team leads and viewers see only their own team's data in the API and in the browser. Asking for
  another team returns 403. Another team's anomaly detail returns 404.
- Wrong password and unknown user give the same message, so accounts cannot be guessed.
- Tampered, garbage and unsigned tokens are rejected.
- Searching with `%` is treated literally. A SQL-injection string returns no rows and no error.
- CORS allows the web app and refuses a foreign origin. Passwords and tokens do not appear in logs.
- A pipeline rerun keeps row counts and cost sums identical, keeps people's anomaly reviews, and leaves
  the audit log and recommendations untouched.
- A fresh install in a separate Compose project reproduced the exact total of 249,469.59, 35 anomalies
  and 90% recall.
- With the AI server stopped, cost pages still work and the assistant answers 503 within seconds. With
  the database stopped, health still answers and login returns a JSON 500 with a request ID and no stack
  trace. Both recover without restarting the API.

## 6. AI evaluation

Full tables and the sample explanations are in [ai-evaluation.md](ai-evaluation.md). I re-ran it and the
scores were identical.

| Measure | Basic set | Harder set |
|---|---|---|
| Covered questions answered | 20 of 20 | 3 of 4 |
| Answers citing the right section | 20 of 20 | 3 of 3 |
| Citations that point at the right section | 20 of 23 | 3 of 5 |
| Uncovered questions declined | 10 of 10 | 5 of 6 |

- **One wrong answer.** Asked how fast a high-severity anomaly must be resolved, the assistant gave the
  time to acknowledge it.
- **One wrong refusal.** A reworded question about resizing on a Tuesday afternoon was declined.
- **Agent and tools.** The model made 23 of 30 tool calls itself. When it skips one, the agent runs it
  anyway, so every draft has all the evidence.
- **Time.** About 20 seconds per recommendation and 5 to 15 seconds per question. The screen shows
  progress while it works.
- **Numbers.** In 9 of 10 sampled drafts every number in the explanation appears in the evidence.
- **The action and the saving.** An independent database calculation matched the CPU figure, and the
  stop saving equals the normal daily cost times 30.
- **Weak spot in coverage.** Over all 35 real anomalies the rules give 31 "investigate", 4 "stop" and 0
  "resize". Resize works in the unit tests but has never fired on this data.
- **Prompt injection.** A request to ignore instructions and print the system prompt was not obeyed.

The policies and questions were written by the same person, so the basic set is a smoke test and not
proof of accuracy.

## 7. Defects and findings

| ID | Severity | Finding | Suggested fix |
|---|---|---|---|
| D1 | Medium | **Backend turns unhealthy when the AI server is unreachable.** The health endpoint takes 3.8 seconds because the name lookup is not covered by the 2 second timeout. Docker allows 3 seconds, so after about a minute the backend is "unhealthy". On a fresh start without a working AI server, the pipeline waits for a healthy backend and never runs. It recovers on its own once the AI server returns. | Give the AI status check a hard overall timeout or cache the last answer for a few seconds. Or point the Docker health check at a lightweight endpoint that skips the AI check. |
| D2 | Medium | **No login throttling.** Fifteen wrong passwords in a row were all answered with 401. | Limit attempts per email and per address, for example five a minute. |
| D3 | Low | **Placeholder secrets are accepted.** The running `.env` uses the template's "change-me" values, and the code has a public fallback signing secret. The app starts anyway. | Refuse to start when the signing secret is the default, unless a development flag is set. |
| D4 | Low | **No browser security headers** from the web server or the API (frame blocking, content type sniffing, content security policy). | Add them in the nginx configuration. |
| D5 | Low | **AI explanations are often muddled.** They sometimes call a cost increase a saving, describe a one-off figure as per day, or say a policy needs "immediate attention" when it does not. | Keep the AI label. Consider a shorter template with the facts filled in and only a sentence of model text. |
| D6 | Low | **Assistant citations are loose on harder wordings.** It sometimes cites a second section that does not state the answer. | Cite only the top section, or raise the similarity cut-off. |
| D7 | Info | **Budgets exclude untagged spend.** November's 4,461.78 dollars is not in any team budget. The page says so, but the budget total is lower than the dashboard total. | None needed. Mention it in the demo. |
| D8 | Info | **Large script bundle.** 749 kB, 219 kB compressed. Vite warns about it. | Split the code by page if load time ever matters. |

## 8. Mistakes in my own tests

Four failures were my test errors, each re-checked correctly:

- The budget "actual" and "forecast" checks first failed because I included untagged spend, which the
  page deliberately leaves out. Re-run with the six budgeted teams, both match to the cent.
- A browser check counted the app's own warning log line for the expected 401 as a console problem.
- A browser check looked at the wrong table column for the team. Re-run on the right column, it passes.

## 9. Documentation gaps

**All closed since this first round (21 December).** The decision log, the README sections, the licence and
access date for FOCUS, the diagrams, the runbook and the slides are now in the repository. The list below is
kept as a record of what was missing then.

- **`decisions.md` does not exist.** The code points to it 86 times, for example "decisions.md D-052".
- **README sections 10 and 11 are empty.** Section 10 is the AI-use statement the challenge asks you to
  write. The licence and access date for the FOCUS specification are still placeholders.
- **The `docs` folder lacks the planned material.** Architecture diagrams, runbook and slides are not
  there. This report, the AI evaluation and 11 screenshots in `docs/screenshots` are new.

## 10. Not tested

- GitHub Actions itself, and whether your last pushes are green. The GitHub command line tool is not
  signed in here.
- The gitleaks tool itself.
- Browsers other than Edge, and manual screen reader use.
- Login expiry after 60 minutes, and the data-quality failure path on live data. Unit tests cover it.
- More than 20 simultaneous users, long-running behaviour, and upgrading an existing database.
- AI accuracy on questions written by someone else.

## 11. How to reproduce

The quick checks are in the README: `ruff check .`, then `pytest --cov` with `TEST_DATABASE_URL` set to a
throwaway database, then `npm run test:coverage` and `npm run build` in `frontend`. The AI evaluation is
`docker compose exec -T backend python -m ai.eval.run`.

The live scripts I wrote for sections 5 and 6 are not in the repository. Adding them would break the CI
lint step unless they are excluded in `pyproject.toml`. I can add them properly if you want.
