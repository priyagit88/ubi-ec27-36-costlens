# CostLens: Multi-Cloud FinOps Cost Intelligence

> UsefulBI Pre-Onboarding Engineering Challenge 2027 · Assignment ID: `UBI-EC27-36` · Candidate: **Priya N** ·
> RV College of Engineering · Office: Bangalore

| Document | What is in it |
|---|---|
| [Technical runbook (Word)](docs/CostLens-Technical-Runbook.docx) | Design, setup, testing evidence, troubleshooting |
| [Presentation (PowerPoint)](docs/CostLens-Presentation.pptx) | 12 slides for the review |
| [Architecture diagrams](docs/diagrams/README.md) | HLD, LLD, ER, pipeline lineage, RAG, agent, approval, deployment |
| [Architecture decisions](docs/adr/README.md) and [decision log](docs/decisions.md) | 5 ADRs with alternatives and trade-offs |
| [Test report](docs/test-report.md) and [AI evaluation](docs/ai-evaluation.md) | Measured results |

## 1. Overview

CostLens turns the billing exports of two cloud providers into one FOCUS-standard cost table, shows each
team what it spends, flags unusual spikes, and uses an AI agent to draft a fix that the team lead must
approve. Everything runs locally with `docker compose up`, with no paid service or API key.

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
| Billing rows that carry the mandatory tags | at least 90% | 95.0% for each provider |
| Spend attributed to a team | not set | 94.5%; the other 5.5% ($13,663) shows in the untagged report |
| Agent recommendations citing a policy | 100% of 10 runs | 10 of 10 |
| Approved actions with an audit record | 100% | 100%, and non-approvers get 403 |
| Dashboard load | under 2 s | 0.54 to 0.86 s in the browser, slowest API call 0.155 s |
| Time to an explained, policy-cited recommendation | not set | median 28 s, CPU only (slower on an 8 GB laptop) |

## 2. Architecture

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

| Tier | Technology | Folder |
|---|---|---|
| Presentation | React 19, Vite, JavaScript (JSX), React Router, Recharts, Tailwind CSS, motion | `frontend/` |
| Application | FastAPI, Pydantic, SQLAlchemy, Alembic, JWT (OAuth2 password flow), Argon2, PostgreSQL 16 | `backend/`, `infra/db/` |
| Data | Python, pandas, Parquet; local folders or S3 through one storage adapter; AWS Lambda handler | `pipelines/`, `data/sample/` |
| AI | Ollama with `qwen3:1.7b` (chat, tool calling) and `nomic-embed-text` (embeddings), pgvector, LangGraph | `ai/` |
| DevOps | Docker, Docker Compose, GitHub Actions (lint, tests, coverage, image builds, gitleaks) | `docker-compose.yml`, `.github/workflows/` |
| Tests and documents | pytest, Vitest; runbook, slides, diagrams, ADRs | `tests/`, `frontend/src/`, `docs/` |

All diagrams are in [docs/diagrams](docs/diagrams/README.md).

## 3. Features

Each feature is listed with its requirement ID and the business outcome it supports.

**Must have**

- [x] **FR-M01** – Seeded billing generator: 2 providers, 90 days, 50,000 rows each, 20 planted anomalies. *Reproducible test data with known answers.*
- [x] **FR-M02** – Both formats mapped to FOCUS columns; a real FOCUS export can be imported too. *One cost table for every provider.*
- [x] **FR-M03** – Gold daily cost by team, service and environment, after 8 quality checks per provider. *Bad data never reaches the dashboard.*
- [x] **FR-M04** – Anomaly detection with a rolling baseline that compares weekdays with weekdays. *Each spike is shown next to its expected cost.*
- [x] **FR-M05** – Cost dashboard and cost list with filters, search and charts. *Teams see their own spend; analysts see everything.*
- [x] **FR-M06** – Policy assistant (RAG) that cites its sources and declines what the policies do not cover. *Quick policy answers that can be checked.*
- [x] **FR-M07** – Optimisation Agent with four tools and a stored step trace; the team lead's approval is enforced by the server and audited. *No action without the owner's consent.*

**Good to have**

- [x] **FR-G01** – Untagged cost report. *Shows which spend has no owner.*
- [x] **FR-G02** – Budget vs actual per team. *Shows who is over budget.*
- [x] **FR-G03** – Month-end forecast. *Overruns are visible before the month ends.*

**Stretch**

- [x] **FR-S01** – Commitment discount simulation. *Helps size a savings plan.*
- [x] **FR-S02** – Slack-style notification preview. *Shows what an alert would look like.*

A Data health page also shows the pipeline runs, quality checks and detector accuracy.

## 4. Datasets

| Dataset | Source URL | Licence | Downloaded on | Volume |
|---|---|---|---|---|
| CostLens synthetic billing: AWS-like and Azure-like exports, resource usage, anomaly answer key (main data) | Generated by [`pipelines/generator`](pipelines/generator), seed 42 | Part of this repository | Generated on each run | 100,000 billing rows (50,000 per provider), 43,200 usage rows, 20 planted anomalies, 1 Sep to 29 Nov 2026 |
| FOCUS specification, FinOps Foundation (target column names and meanings) | https://focus.finops.org/ and https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS_Spec | CC BY 4.0 | Licence checked 24 Dec 2026 | Specification, no rows |
| FOCUS sample data, FinOps Foundation: `FOCUS-1.0/focus_sample_100000.csv.gz` (testing the FOCUS import; not committed) | https://github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS-Sample-Data | CC BY 4.0 | 22 Dec 2026, licence checked 24 Dec 2026 | 100,000 rows from AWS, Microsoft, Oracle and Google Cloud |

Synthetic data: `python -m pipelines.run_pipeline --generate --seed 42`. A small sample (about 7,700 billing
rows) is committed in [`data/sample/`](data/sample); the full files are generated and not committed. The
synthetic data contains no real account IDs. Provider names only describe the export formats being imitated.

## 5. Prerequisites

- Docker Desktop with Docker Compose v2, and Git.
- A machine with 8 GB of RAM. No GPU is needed. Close other heavy programs before using the AI features.
- Ollama does **not** need to be installed: it runs as a Compose service, and the first start downloads
  `qwen3:1.7b` and `nomic-embed-text` (about 1.7 GB, once).
- Optional: an AWS account (see section 9). None was used for this project.

## 6. Configuration

Copy `.env.example` to `.env` and set your own values. **Never commit `.env`**; it is git-ignored.

| Variable | Purpose |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT` | PostgreSQL connection |
| `JWT_SECRET`, `JWT_EXPIRE_MINUTES` | Login token signing secret and lifetime |
| `APP_ENV` | `development` or `production`; production refuses to start with the placeholder `JWT_SECRET` |
| `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS` | Wrong passwords allowed before login answers 429 |
| `LOG_LEVEL` | Log detail of the backend |
| `CORS_ORIGINS` | Browser origins allowed to call the API |
| `SEED_DEMO_DATA`, `DEMO_USER_PASSWORD` | Create the demo teams, budgets and users, and their password |
| `OLLAMA_BASE_URL`, `LLM_MODEL`, `EMBED_MODEL` | Local AI server, chat model and embedding model |
| `LLM_TIMEOUT_SECONDS`, `LLM_THINK` | Time limit per model call; Qwen3's slower thinking mode (off) |
| `S3_BUCKET`, `S3_PREFIX`, `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `AWS_REGION` | Only for the optional S3 profile |
| `VITE_API_BASE_URL` | API address built into the frontend |

`.env.example` holds dummy values only. There are no credentials, keys or tokens in the code or the Git
history (checked with gitleaks; one false positive in a test is listed in `.gitleaksignore`).

## 7. Run locally

### Option A: ready-made images (no build, no `.env`)

The images are published on GitHub Container Registry. The database image already holds the demo data
(a dump taken on 31 December 2026: 100,000 billing rows, 35 anomalies, 15 recommendations, budgets, demo users and
the policy embeddings). The AI image already holds `qwen3:1.7b` and `nomic-embed-text` at the tested versions. So
you get the same data, logins and AI features as the screenshots, and after the first download it works offline.

You need only Docker Desktop and the file [`docker-compose.ghcr.yml`](docker-compose.ghcr.yml): clone the repo or
download that one file.

```bash
docker compose -f docker-compose.ghcr.yml up -d
```

Then open http://localhost:8080 and sign in as `finops@costlens.example` with the password `change-me-demo`.

- The first start downloads about 3 GB of images and loads the data. It is ready in about a minute after that.
  To check, open http://localhost:8000/health and look for `"database":"up"` and `"ai":"up"`.
- Port 8080 taken? Set another port with `FRONTEND_PORT=8088 docker compose -f docker-compose.ghcr.yml up -d`.
  In PowerShell: `$env:FRONTEND_PORT=8088; docker compose -f docker-compose.ghcr.yml up -d`. The API must stay on 8000,
  because the web app calls it there.
- Re-run the pipeline: `docker compose -f docker-compose.ghcr.yml run --rm pipeline`.
- S3 and Lambda emulation: `docker compose -f docker-compose.ghcr.yml --profile s3 up -d`.
- Stop: `docker compose -f docker-compose.ghcr.yml down`. Adding `-v` deletes the database volume too; the next
  start loads the demo data again from the image.
- The default passwords and `JWT_SECRET` in this file are demo values. Set your own in a `.env` file next to it
  before using it anywhere other than your own machine.

| Image | Contents |
|---|---|
| [`ghcr.io/priyagit88/costlens-frontend`](https://github.com/priyagit88/ubi-ec27-36-costlens/pkgs/container/costlens-frontend) | React app served by nginx |
| [`ghcr.io/priyagit88/costlens-backend`](https://github.com/priyagit88/ubi-ec27-36-costlens/pkgs/container/costlens-backend) | FastAPI API, the policy assistant and the agent |
| [`ghcr.io/priyagit88/costlens-db`](https://github.com/priyagit88/ubi-ec27-36-costlens/pkgs/container/costlens-db) | PostgreSQL 16 with pgvector and the demo data |
| [`ghcr.io/priyagit88/costlens-ollama`](https://github.com/priyagit88/ubi-ec27-36-costlens/pkgs/container/costlens-ollama) | Ollama 0.40.21 with both models |
| [`ghcr.io/priyagit88/costlens-pipeline`](https://github.com/priyagit88/ubi-ec27-36-costlens/pkgs/container/costlens-pipeline) | The data pipeline |
| [`ghcr.io/priyagit88/costlens-lambda`](https://github.com/priyagit88/ubi-ec27-36-costlens/pkgs/container/costlens-lambda) | The pipeline as an AWS Lambda image |

The images are built and pushed by [`.github/workflows/images.yml`](.github/workflows/images.yml) when a
version tag such as `v1.0.0` is pushed. Each image is tagged with the version and `latest`; set
`COSTLENS_TAG=1.0.0` to pin one. The database and AI images are defined in [`infra/ghcr/`](infra/ghcr).

### Option B: build from source

```bash
git clone https://github.com/priyagit88/ubi-ec27-36-costlens.git
cd ubi-ec27-36-costlens
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
                                # then change the passwords and JWT_SECRET in .env
docker compose up --build -d
```

| Service | URL |
|---|---|
| Web app | http://localhost:8080 |
| API docs (Swagger) | http://localhost:8000/docs |
| Health | http://localhost:8000/health |

What happens: the database starts; the backend runs the migrations and seeds the demo users, teams and
budgets; Ollama downloads the models once; the pipeline generates the data, runs every stage, loads
PostgreSQL and exits. If port 8080, 8000 or 5432 is taken, change the left-hand port in `docker-compose.yml`.

**Demo logins.** The password for every demo user is `DEMO_USER_PASSWORD` from your `.env`.

| Role | Email | Can |
|---|---|---|
| Admin | `admin@costlens.example` | Everything, all teams |
| FinOps analyst | `finops@costlens.example` | All teams; draft and carry out recommendations; no approvals |
| Team lead | `lead.payments@costlens.example` (also `lead.checkout@`, `lead.search@`, `lead.data-platform@`, `lead.ml-platform@`, `lead.web-frontend@`) | Own team; approve or reject its recommendations |
| Viewer | `viewer.checkout@costlens.example` | Read-only, own team |

**Run the pipeline again**

```bash
docker compose run --rm pipeline                                    # generate + full run (the default)
python -m pipelines.run_pipeline --focus-file path/to/focus.csv.gz  # import a real FOCUS export (outside Docker)
```

Stages: generate, bronze, silver, quality, gold, anomalies, evaluate, publish. Each stage replaces its own
partition (`provider=<p>/period=<start>_<end>`), so a re-run gives the same rows and totals. If an
error-level quality check fails, the run stops before Gold and exits with code 1. Every run is recorded on
the Data health page.

**Stop:** `docker compose down`. Adding `-v` also deletes the database and the downloaded models.

## 8. Tests and CI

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
skipped without one. Latest results (29 December 2026): 365 Python tests with 96% coverage and ruff clean; 112 frontend
tests with 84% line coverage, no lint errors and a successful build.

`.github/workflows/ci.yml` runs on every push and pull request: Python lint and tests with the 60% gate,
frontend lint, tests and build, Docker builds of all four images, and a gitleaks scan of the full history.

## 9. Deployment

**Local (the supported deployment).** Follow section 7, then check:

- [ ] `docker compose ps -a` shows `db`, `backend`, `frontend` and `ollama` running, and `pipeline` and `ollama-pull` as `Exited (0)`
- [ ] http://localhost:8000/health shows `"status":"ok"` and `"database":"up"`; `"ai":"up"` appears once the models are downloaded
- [ ] You can sign in at http://localhost:8080 as `finops@costlens.example`
- [ ] The dashboard shows a total billed cost of about $249,470
- [ ] Data health shows 16 of 16 quality checks passed and 90% recall
- [ ] The Assistant answers "Which tags are mandatory?" and lists its source

Checked on a clean clone on 24 December 2026 with 7.6 GB of memory given to Docker: the images built in 84 s,
the pipeline finished 160 s after the start and the models finished downloading after 250 s. The base images were already on
the machine, so a new machine needs extra download time.

**S3 and Lambda, emulated locally (optional).** `docker compose --profile s3 up -d` adds MinIO as an S3
stand-in, creates the bucket, runs the same pipeline with `PIPELINE_STORAGE=s3`, and starts AWS's Lambda
emulator on port 9100 with `pipelines/lambda_handler.py`.

**Real AWS (optional, not performed).** In short:

1. Create a zero-spend budget alert, then an S3 bucket.
2. Push the image built from `pipelines/Dockerfile.lambda` to ECR and create a Lambda function from it, with an
   IAM role for the bucket and an S3 trigger on `landing/`.
3. Set `PIPELINE_STORAGE=s3` and `S3_BUCKET`, leave `S3_ENDPOINT_URL` empty, and point `PIPELINE_DATABASE_URL`
   to a PostgreSQL with pgvector.
4. Run the backend and frontend images on a container host behind HTTPS. Delete everything after the evaluation.

Details are in section 14 of the runbook. The S3 path was tested only with moto and MinIO, and Lambda only with
the emulator.

## 10. RAG evaluation results

Run on 29 December 2026 with `qwen3:1.7b` and `nomic-embed-text`. The questions are in
[`ai/eval/questions.json`](ai/eval/questions.json) and the full results, including every miss, in
[docs/ai-evaluation.md](docs/ai-evaluation.md).

| Metric | Result |
|---|---|
| Questions (unanswerable) | 44 (16) |
| Retrieval hit rate @4 | 28 of 28 (100%) |
| Answer correctness: answerable questions answered with the expected fact | 26 of 28 (93%); the other 2 were declined |
| Answers that cite the right section | 25 of 26 (96%) |
| Unanswerable questions declined | 16 of 16 (100%) |
| Agent recommendations citing a policy | 10 of 10 |
| Agent tool calls chosen by the model | 37 of 40 (92%); the agent runs any it skips |

The policies and the questions were written by the same person, so this is a smoke test and not proof of
accuracy on other people's questions.

## 11. Screenshots

Taken on 29 December 2026 from the running application with the seeded data. All figures are synthetic.
The files are in [`docs/screenshots/`](docs/screenshots/), and Appendix A of the
[runbook](docs/CostLens-Technical-Runbook.docx) describes each screen.

| Dashboard (FinOps analyst) | Costs |
|---|---|
| ![Dashboard: totals, daily cost by provider, cost by team](docs/screenshots/dashboard.png) | ![Costs: every Gold row, searchable and filterable](docs/screenshots/costs.png) |
| **Anomalies** | **Optimisation agent** |
| ![Anomaly detail with the expected cost line](docs/screenshots/anomaly-detail.png) | ![Recommendation, AI explanation and the agent step trace](docs/screenshots/optimisation.png) |
| **Approvals (Data Platform team lead)** | **Policy assistant** |
| ![Approve or reject a pending recommendation](docs/screenshots/approvals.png) | ![Cited answer from the change approval policy](docs/screenshots/assistant.png) |
| **Budgets** | **Data health** |
| ![Month-end forecast, budget vs actual, untagged cost](docs/screenshots/budgets.png) | ![Pipeline runs, quality checks and detection score](docs/screenshots/data-health.png) |
| **Sign in** | **API docs (Swagger)** |
| ![Sign-in page](docs/screenshots/login.png) | ![Swagger UI listing every endpoint](docs/screenshots/swagger.png) |

| Phone: dashboard | Phone: anomalies |
|---|---|
| <img src="docs/screenshots/mobile-dashboard.png" alt="Dashboard at phone width" width="260"> | <img src="docs/screenshots/mobile-anomalies.png" alt="Anomalies at phone width" width="260"> |

## 12. Acknowledgements and AI assistance

**Data and specification.** FOCUS is a project of the FinOps Foundation. The specification and sample data are
© Joint Development Foundation Projects, LLC, FOCUS Series, and used under CC BY 4.0.

**AI assistance.** I used Claude Code (Anthropic) as a coding assistant throughout the project: to discuss the design, write
and refactor code and tests, run test sessions, and draft documentation, the
runbook and the slides. I chose the architecture and the trade-offs, reviewed and ran every change, and
checked the results against the assignment. The application's own AI features use only local open-weight
models through Ollama; no billing data was sent to any external AI service.

## 13. Known limitations

- **The assistant is cautious.** Every unanswerable question is declined, but 2 of 28 covered questions are
  declined too, both reworded yes/no questions. One answer cites a neighbouring section instead of the right one.
- **AI explanations can be muddled**, because the local model is small. They are labelled as AI-written. The
  action and the saving come from fixed rules, not from the model.
- **AI speed depends on the machine.** Without a GPU, a recommendation can take a minute or more on an 8 GB laptop.
- **Two of the 20 planted anomalies are missed**, because one resource's spike is diluted in its team's total.
- **Budgets cover tagged spend only**, so the budget total is lower than the dashboard total.

The runbook has the full list.

### Assumptions

- Two providers are enough to prove the mapping; their exports imitate AWS CUR and Azure cost details
  loosely, as the assignment allows.
- `team`, `environment` and `cost_center` are the mandatory tags. Untagged spend belongs to no team.
- Billed cost is the default measure; effective cost (after discounts) is available as an option.
- Budgets are monthly per team and cover tagged spend only.
- "Stop" and "resize" are simulated: approval and execution are recorded, no cloud resource is touched.
- Savings are estimates from list prices and average CPU, and are labelled as estimates.
- One reviewer machine with 8 GB of RAM and no GPU; AI answers take seconds, not milliseconds.

### Out of scope

- Deployment to a real AWS account, API Gateway and real cloud billing APIs.
- Real execution of stop or resize actions on cloud resources.
- Single sign-on, multi-tenant isolation and user management screens.
- Currency conversion (all data is in USD) and amortisation of reservations.
- Email or Slack delivery of alerts (only a preview is shown).
- Streaming or hourly ingestion; the pipeline runs per period.
