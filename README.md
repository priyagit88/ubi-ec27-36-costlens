# CostLens: Multi-Cloud FinOps Cost Intelligence

UsefulBI Pre-Onboarding Engineering Challenge 2027 · Assignment **UBI-EC27-36**
Candidate: **Priya N** · College: **RV College of Engineering** · Office: Bangalore

CostLens turns the billing exports of two cloud providers into one FOCUS-standard cost table, shows each
team what it spends, flags unusual spikes, and uses an AI agent to draft a fix that the team lead must
approve. Everything runs locally with `docker compose up`, with no paid service or API key.

| Document | What is in it |
|---|---|
| [Technical runbook (Word)](docs/CostLens-Technical-Runbook.docx) | Design, setup, testing evidence, troubleshooting |
| [Presentation (PowerPoint)](docs/CostLens-Presentation.pptx) | 12 slides for the review |
| [Architecture diagrams](docs/diagrams/README.md) | HLD, LLD, ER, pipeline lineage, RAG, agent, approval, deployment |
| [Architecture decisions](docs/adr/README.md) and [decision log](docs/decisions.md) | 5 ADRs with alternatives and trade-offs |
| [Test report](docs/test-report.md) and [AI evaluation](docs/ai-evaluation.md) | Measured results |

---

## 1. Problem, users and KPIs

**Problem.** Each cloud bills in its own format with its own column names. Cost is attributed to teams
only through tags, which are often missing. Spikes are noticed late, nobody can quickly say why, and
optimisation advice is generic instead of tied to a resource and a policy.

**Users.**

- **FinOps analysts** need one view of all spend, see anomalies early and prepare evidence-based actions.
- **Engineering team leads** need to see their own team's cost and approve or reject actions on their
  resources.

**KPIs, with the values measured on the seeded data set.**

| KPI | Target | Measured |
|---|---|---|
| Billing lines mapped to FOCUS, with no null BilledCost | 100% | 100,000 of 100,000, 0 nulls |
| Dashboard totals equal the raw bills | 0 difference | 0.00 difference across provider, team, date and cost measure filters ($249,469.59 total) |
| Planted anomalies found (recall) | at least 80% | 90% (18 of 20), precision 100% |
| Spend attributable to a team (tag coverage) | at least 90% | 95.0% for each provider; the rest shows in the untagged report |
| Agent recommendations citing a policy | 100% of 10 runs | 10 of 10 |
| Approved actions with an audit record | 100% | 100%, and non-approvers get 403 |
| Dashboard load | under 2 s | 0.54 to 0.86 s in the browser, slowest API call 0.155 s |
| Time to an explained, policy-cited recommendation | not set | median 28 s on a CPU-only laptop |

## 2. What CostLens does, and why it matters

| Feature | Requirement | Business outcome |
|---|---|---|
| Seeded generator for two providers, 90 days, 50,000 rows each, 20 planted anomalies | FR-M01 | Reproducible test data with known answers |
| Bronze, Silver, Gold pipeline mapping both formats to FOCUS, with 8 quality checks per provider | FR-M02, FR-M03 | One trusted cost table; bad data never reaches the dashboard |
| Real FOCUS import (`--focus-file`) | FR-M02 | Works with genuine FOCUS exports, tested on 100,000 rows from 4 clouds |
| Anomaly detection with a same-day-type rolling baseline | FR-M04 | Spikes surface the day after they happen, with the expected cost beside the actual |
| Dashboard and cost list with filters, search and charts | FR-M05 | Each team sees its own spend; analysts see everything |
| Policy assistant (RAG) with citations, declining what the policies do not cover | FR-M06 | Policy answers in seconds, never invented |
| Optimisation Agent with four tools and a stored step trace | FR-M07 | An explained action and estimated saving, with evidence |
| Team-lead approval enforced by the server, append-only audit log | FR-M07 | No action without the owner's consent; full trail |
| Untagged cost report, budget vs actual, month-end forecast | FR-G01 to FR-G03 | Close attribution gaps; see overruns before month end |
| Commitment discount simulator, Slack-style alert preview | FR-S01, FR-S02 | Size savings plans; show what an alert would look like |
| Data health page: pipeline runs, quality checks, detector recall | 6.4 | Trust in the numbers is visible, not assumed |

## 3. Architecture

```mermaid
flowchart LR
  UI["React SPA<br/>(nginx)"] -->|"JSON + JWT"| API["FastAPI<br/>auth, roles, audit"]
  API --> RAG["Policy assistant<br/>(RAG)"]
  API --> AG["Optimisation Agent<br/>(LangGraph)"]
  API --> PG[("PostgreSQL 16<br/>+ pgvector")]
  RAG --> OL["Ollama<br/>qwen3:1.7b, nomic-embed-text"]
  AG --> OL
  LAKE[("Bronze / Silver / Gold<br/>local folders or S3")] <--> PIPE["Pipeline job"]
  PIPE -->|"publish"| PG
```

| Tier | Technology |
|---|---|
| Presentation | React 19, Vite, JavaScript (JSX), React Router, Recharts, Tailwind CSS, motion |
| Application | FastAPI, Pydantic, SQLAlchemy, Alembic, JWT (OAuth2 password flow), Argon2 |
| Data | PostgreSQL 16 with pgvector |
| Data engineering | Python, pandas, Parquet; local folders or S3 through one storage adapter; AWS Lambda handler |
| AI | Ollama with `qwen3:1.7b` (chat, tool calling) and `nomic-embed-text` (embeddings), LangGraph |
| DevOps | Docker, Docker Compose, GitHub Actions (lint, tests, coverage, image builds, gitleaks) |

All eight diagrams are in [docs/diagrams](docs/diagrams/README.md).

## 4. Repository layout

```
frontend/      React app (pages, components, tests)
backend/       FastAPI app "app": routers, services, schemas, models, Alembic migrations, seed
pipelines/     generator, bronze, silver, quality, gold, anomalies, evaluate, publish, storage, Lambda
ai/            policy corpus (ai/policies), RAG, agent, rules (recommend.py), evaluation set
infra/db/      database init SQL (enables pgvector)
tests/         backend/, pipelines/, ai/ (pytest)
data/sample/   small committed sample of both exports, usage and the anomaly answer key
docs/          runbook, presentation, diagrams, ADRs, decision log, test report, AI evaluation
```

## 5. Quick start

**Needs:** Docker Desktop with Compose v2, Git, and about 8 GB of RAM. The first start downloads the two
models (about 1.7 GB), which takes most of the time.

```bash
git clone https://github.com/priyagit88/ubi-ec27-36-costlens.git
cd ubi-ec27-36-costlens
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
                                # then change the passwords and JWT_SECRET in .env
docker compose up --build -d
```

What happens: the database starts; the backend runs the Alembic migrations and seeds demo users,
teams and budgets; Ollama downloads the models once; the pipeline generates the seeded data, runs every
stage and loads PostgreSQL, then exits.

| Service | URL |
|---|---|
| Web app | http://localhost:8080 |
| Swagger UI | http://localhost:8000/docs |
| Health | http://localhost:8000/health |

If port 8080, 8000 or 5432 is taken on your machine, change the left-hand port in `docker-compose.yml`
or add an override file.

**Demo logins.** The password for every demo user is `DEMO_USER_PASSWORD` from your `.env`.

| Role | Email | Can |
|---|---|---|
| Admin | `admin@costlens.example` | Everything, all teams |
| FinOps analyst | `finops@costlens.example` | All teams; draft and carry out recommendations; no approvals |
| Team lead | `lead.payments@costlens.example` (also `lead.checkout@`, `lead.search@`, `lead.data-platform@`, `lead.ml-platform@`, `lead.web-frontend@`) | Own team; approve or reject its recommendations |
| Viewer | `viewer.checkout@costlens.example` | Read-only, own team |

Stop with `docker compose down`. Add `-v` to delete the database and model volumes too.

## 6. Running the pipeline

```bash
docker compose run --rm pipeline                                  # generate + full run (the default)
python -m pipelines.run_pipeline --generate --seed 42             # same, outside Docker
python -m pipelines.run_pipeline --focus-file path/to/focus.csv.gz  # import a real FOCUS export
```

Stages: generate, bronze, silver, quality, gold, anomalies, evaluate, publish. Each stage replaces its own
partition (`provider=<p>/period=<start>_<end>`), so re-running gives the same rows and totals. If an
error-level quality check fails, the run stops before Gold and exits with code 1. Every run is recorded
on the Data health page.

**S3 and Lambda (local emulation).** `docker compose --profile s3 up -d` adds MinIO as an S3 stand-in,
creates the bucket, runs the same pipeline with `PIPELINE_STORAGE=s3`, and starts AWS's Lambda emulator on
port 9100 with `pipelines/lambda_handler.py`. On real AWS, leave `S3_ENDPOINT_URL` empty and use an IAM
role. This path was tested with moto and MinIO only; nothing was deployed to an AWS account.

## 7. Tests, lint and CI

```bash
# Python 3.12
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
ruff check .
TEST_DATABASE_URL=postgresql+psycopg://USER:PASS@localhost:5432/costlens_test pytest --cov --cov-fail-under=60

# Frontend (Node 24, as in CI)
cd frontend && npm ci && npm run lint && npm run test:coverage && npm run build

# AI evaluation against the running stack
docker compose exec -T backend python -m ai.eval.run
```

Database tests need a throw-away PostgreSQL database with pgvector in `TEST_DATABASE_URL`; they are
skipped without one. Latest results: 349 Python tests with 96% coverage, 106 frontend tests with 83%
line coverage, lint clean.

`.github/workflows/ci.yml` runs on every push and pull request: Python lint and tests with the 60% gate,
frontend lint, tests and build, Docker builds of all four images, and a gitleaks scan of the full history.

## 8. Configuration and secrets

All settings come from environment variables; `.env.example` lists every one with dummy values. `.env`
is git-ignored. With `APP_ENV=production` the backend refuses to start with the placeholder JWT secret.
No credentials, keys or tokens are in the code or the Git history (gitleaks; one false positive on an S3
object key in a test is listed in `.gitleaksignore`).

## 9. Datasets and acknowledgements

| Dataset | Use | Source | Licence | Date |
|---|---|---|---|---|
| CostLens synthetic billing (AWS-like and Azure-like exports, resource usage, anomaly answer key) | Main data set | Generated by `pipelines/generator`, seed 42; sample in `data/sample/` | Part of this repository | Generated on each run |
| FOCUS specification, FinOps Foundation | Target column names and meanings for `billing_focus` | https://focus.finops.org/ and https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS_Spec | CC BY 4.0 | Licence checked 24 Dec 2026 |
| FOCUS sample data, FinOps Foundation (`FOCUS-1.0/focus_sample_100000.csv.gz`, 100,000 rows from AWS, Microsoft, Oracle and Google Cloud) | Testing the real FOCUS import; not committed | https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS-Sample-Data | CC BY 4.0 | Downloaded 22 Dec 2026, licence checked 24 Dec 2026 |

FOCUS is a project of the FinOps Foundation; the specification and sample data are © Joint Development
Foundation Projects, LLC, FOCUS Series, and used under CC BY 4.0. The synthetic data contains no real
account IDs. Provider names are used only to describe the export formats being imitated.

## 10. Screenshots

Screenshots of every screen at 1280 px and 375 px are in the runbook (section 17) and the presentation.
Image files are kept out of the repository by choice, to keep it small.

## 11. Use of AI assistance

I used Claude Code (Anthropic) as a coding assistant throughout the project: to discuss the design, write
and refactor code and tests, run test sessions, and draft documentation, including this README, the
runbook and the slides. I chose the architecture and the trade-offs, reviewed and ran every change, and
checked the results against the assignment. The application's own AI features use only local open-weight
models through Ollama; no billing data was sent to any external AI service.

## 12. Assumptions

- Two providers are enough to prove the mapping; their exports imitate AWS CUR and Azure cost details
  loosely, as the assignment allows.
- `team`, `environment` and `cost_center` are the mandatory tags. Untagged spend belongs to no team.
- Billed cost is the default measure; effective cost (after discounts) is available as an option.
- Budgets are monthly per team and cover tagged spend only.
- "Stop" and "resize" are simulated: approval and execution are recorded, no cloud resource is touched.
- Savings are estimates from list prices and average CPU, and are labelled as estimates.
- One reviewer machine with 8 GB of RAM and no GPU; AI answers take seconds, not milliseconds.

## 13. Out of scope

- Deployment to a real AWS account, API Gateway and real cloud billing APIs.
- Real execution of stop or resize actions on cloud resources.
- Single sign-on, multi-tenant isolation and user management screens.
- Currency conversion (all data is in USD) and amortisation of reservations.
- Email or Slack delivery of alerts (only a preview is shown).
- Streaming or hourly ingestion; the pipeline runs per period.

## 14. Known limitations

See the runbook for the full list. In short: the small local model writes some muddled explanations
(labelled as AI-written); one of 16 unanswerable test questions was answered instead of declined; the
"resize" rule never fired on the seeded data; two planted anomalies are missed because they are diluted
at the series level.
