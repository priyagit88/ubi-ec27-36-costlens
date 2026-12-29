# Architecture diagrams

Mermaid sources, drawn by GitHub when this page is viewed. Each diagram also has its own `.mmd` file.
They follow the implemented code: services from `docker-compose.yml`, tables from the Alembic
migrations, limits and thresholds from `ai/` and `pipelines/`.

## 1. High-level design (three tiers)

Source: [`01-architecture.mmd`](01-architecture.mmd)

```mermaid
flowchart TB
  subgraph P["Presentation tier"]
    UI["React 19 + Vite SPA (JSX)<br/>served by nginx"]
  end
  subgraph A["Application tier"]
    API["FastAPI REST API<br/>JWT auth, roles, services, audit"]
    RAG["Policy assistant (RAG)<br/>top 4, cosine ≥ 0.55"]
    AG["Optimisation Agent<br/>LangGraph, 4 tools"]
  end
  subgraph D["Data and AI tier"]
    PG[("PostgreSQL 16<br/>+ pgvector")]
    OL["Ollama<br/>qwen3:1.7b<br/>nomic-embed-text"]
    PIPE["Pipeline job<br/>Bronze → Silver → Gold"]
    LAKE[("CSV + Parquet<br/>local or S3")]
  end
  UI -->|"JSON + JWT"| API
  API --> RAG
  API --> AG
  API -->|"SQL"| PG
  RAG --> OL
  AG --> OL
  PIPE -->|"publish"| PG
  PIPE <--> LAKE
```

## 2. Low-level design: modules and request flow

Source: [`02-components.mmd`](02-components.mmd)

```mermaid
flowchart LR
  subgraph FE["frontend/src"]
    direction TB
    PAGES["pages/*Page.jsx"]
    COMP["components/<br/>charts, lists, ui"]
    APIJS["api.js<br/>fetch + JWT"]
    PAGES --> COMP
    PAGES --> APIJS
  end
  subgraph BE["backend/app"]
    direction TB
    R["routers/<br/>9 domains"]
    AU["auth.py<br/>roles, team scope"]
    S["services/<br/>business rules"]
    SC["schemas/<br/>Pydantic"]
    M["models.py<br/>SQLAlchemy"]
    R --> AU
    R --> SC
    R --> S
    S --> M
  end
  subgraph AI["ai/"]
    direction TB
    RAGM["rag.py"]
    AGM["agent.py<br/>LangGraph"]
    REC["recommend.py<br/>rules"]
    POL["policy.py<br/>chunks"]
    LLM["llm.py<br/>Ollama client"]
    RAGM --> POL
    AGM --> REC
    RAGM --> LLM
    AGM --> LLM
  end
  APIJS -->|"HTTP"| R
  S --> RAGM
  S --> AGM
  M --> DB[("PostgreSQL<br/>+ pgvector")]
```

## 3. Database ER diagram (all tables)

Source: [`03-er.mmd`](03-er.mmd)

```mermaid
erDiagram
  teams ||--o{ users : "team_id (FK)"
  teams ||--o{ budgets : "team_id (FK)"
  users ||--o{ audit_log : "user_id (FK)"
  users ||--o{ recommendations : "created_by / decided_by / executed_by (FK)"
  users ||--o{ cost_anomalies : "status_updated_by (FK)"
  cost_anomalies ||..o{ recommendations : "anomaly_id (logical)"
  teams ||..o{ daily_team_cost : "team (logical)"
  billing_focus }o..|| daily_team_cost : "summed by the pipeline (lineage)"
  daily_team_cost ||..o{ cost_anomalies : "detected from (lineage)"
  resource_usage }o..o{ recommendations : "resource_id (evidence)"
  teams { varchar id PK
    varchar name
    varchar cost_center UK }
  users { int id PK
    varchar email UK
    varchar full_name
    varchar password_hash "Argon2"
    varchar role "admin|finops|team_lead|viewer"
    varchar team_id FK
    bool is_active }
  budgets { int id PK
    varchar team_id FK
    date month
    numeric amount }
  billing_focus { bigint id PK
    varchar line_item_id
    varchar provider
    timestamptz charge_period_start
    varchar service_name
    varchar resource_id
    numeric billed_cost
    numeric effective_cost
    jsonb tags
    varchar x_team
    varchar period }
  daily_team_cost { bigint id PK
    date usage_date
    varchar provider
    varchar team
    varchar environment
    varchar service_name
    numeric billed_cost
    numeric effective_cost
    int line_count }
  cost_anomalies { varchar anomaly_id PK
    date usage_date
    varchar team
    varchar service_name
    numeric actual_cost
    numeric expected_cost
    numeric z_score
    varchar severity
    varchar status
    int status_updated_by FK }
  recommendations { int id PK
    varchar anomaly_id
    varchar action
    numeric estimated_savings
    varchar savings_period
    jsonb evidence "step trace"
    varchar status "pending|approved|rejected|executed"
    int created_by FK
    int decided_by FK
    int executed_by FK }
  audit_log { bigint id PK
    timestamptz created_at
    int user_id FK
    varchar action
    varchar entity_type
    varchar entity_id
    jsonb old_value
    jsonb new_value }
  resource_usage { bigint id PK
    varchar resource_id
    date usage_date
    float cpu_avg_pct
    float cpu_p95_pct }
  policy_chunks { int id PK
    varchar doc_id
    varchar section
    text content
    vector embedding "768-d" }
  dq_results { int id PK
    varchar check_name
    varchar provider
    varchar severity
    varchar status
    int failed_rows }
  pipeline_runs { varchar run_id PK
    varchar status
    timestamptz started_at
    jsonb stages }
```

## 3a. ER detail: application tables

Source: [`03a-er-application.mmd`](03a-er-application.mmd)

```mermaid
erDiagram
  teams ||--o{ users : "team_id"
  teams ||--o{ budgets : "team_id"
  users ||--o{ audit_log : "user_id"
  users ||--o{ recommendations : "created_by, decided_by, executed_by"
  users ||--o{ cost_anomalies : "status_updated_by"
  cost_anomalies ||..o{ recommendations : "anomaly_id"
  teams { varchar id PK
    varchar cost_center UK }
  users { int id PK
    varchar email UK
    varchar role
    varchar team_id FK }
  budgets { int id PK
    varchar team_id FK
    date month
    numeric amount }
  audit_log { bigint id PK
    int user_id FK
    varchar action
    varchar entity_id
    jsonb new_value }
  cost_anomalies { varchar anomaly_id PK
    varchar team
    numeric z_score
    varchar severity
    varchar status }
  recommendations { int id PK
    varchar anomaly_id
    varchar action
    numeric estimated_savings
    jsonb evidence
    varchar status }
```

## 3b. ER detail: data and AI tables

Source: [`03b-er-data.mmd`](03b-er-data.mmd)

```mermaid
erDiagram
  billing_focus }o..|| daily_team_cost : "summed into"
  daily_team_cost ||..o{ cost_anomalies : "detected from"
  billing_focus { varchar line_item_id
    varchar provider
    timestamptz charge_period_start
    varchar service_name
    varchar resource_id
    numeric billed_cost
    jsonb tags }
  daily_team_cost { date usage_date
    varchar provider
    varchar team
    varchar environment
    varchar service_name
    numeric billed_cost }
  cost_anomalies { varchar anomaly_id PK
    numeric actual_cost
    numeric expected_cost }
  resource_usage { varchar resource_id
    date usage_date
    float cpu_avg_pct }
  policy_chunks { varchar doc_id
    varchar section
    vector embedding }
  dq_results { varchar check_name
    varchar status }
  pipeline_runs { varchar run_id PK
    jsonb stages }
```

## 4. Data pipeline and lineage

Source: [`04-pipeline.mmd`](04-pipeline.mmd)

```mermaid
flowchart TB
  GEN["Seeded generator, seed 42<br/>AWS-like + Azure-like CSV<br/>50,000 rows each, 90 days"] --> LAND[("landing/")]
  FOC["or a real FOCUS export<br/>--focus-file"] --> LAND
  LAND --> BR["Bronze<br/>unchanged copy + manifest<br/>(rows, SHA-256)"]
  BR --> SI["Silver<br/>billing_focus Parquet<br/>FOCUS columns"]
  SI --> DQ{"Quality<br/>8 checks per provider"}
  DQ -->|"error"| STOP["Run failed<br/>exit code 1"]
  DQ -->|"pass"| GO["Gold<br/>daily_team_cost"]
  GO --> AN["Anomalies<br/>rolling baseline"]
  AN --> EV["Evaluate<br/>recall, precision"]
  EV --> PUB["Publish<br/>one transaction"]
  PUB --> DB[("PostgreSQL")]
```

## 5. RAG flow (policy assistant)

Source: [`05-rag.mmd`](05-rag.mmd)

```mermaid
flowchart TB
  MD["6 policies<br/>ai/policies/*.md"] --> CH["One chunk per<br/>## section (22)"]
  CH --> EM["Embed<br/>nomic-embed-text"]
  EM --> VS[("policy_chunks<br/>pgvector")]
  Q["Question + optional<br/>policy filter"] --> QE["Embed the question"]
  QE --> RET["Top 4 sections<br/>by cosine similarity"]
  VS --> RET
  RET --> G1{{"Gate 1<br/>Best match ≥ 0.55?"}}
  G1 -->|"yes"| LLM["qwen3:1.7b fills JSON: asks,<br/>quote, covered, answer, sources"]
  LLM --> G2{{"Gate 2<br/>Covered, valid source,<br/>quote found in the policy?"}}
  G2 -->|"yes"| G3{{"Gate 3, second look<br/>Does the quote answer<br/>the question?"}}
  G3 -->|"yes, or a yes/no question<br/>(gate 3 is skipped)"| ANS["Answer with citations"]
  G1 -->|"no"| DEC["Not found in the<br/>available sources."]
  G2 -->|"no"| DEC
  G3 -->|"no"| DEC
```

## 6. Optimisation Agent workflow

Source: [`06-agent.mmd`](06-agent.mmd)

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant API as API
  participant AG as Agent
  participant LLM as Model
  participant T as Tools
  participant DB as Database
  U->>API: POST draft
  API->>AG: run (5 turns, 8 calls, 150 s)
  loop until done or a limit
    AG->>LLM: evidence + tool list
    LLM-->>AG: tool call
    AG->>T: run tool, add to trace
    T-->>AG: result
  end
  AG->>T: run any skipped tool
  AG->>AG: rules pick action + saving
  AG->>LLM: explain from evidence
  LLM-->>AG: explanation
  AG->>DB: save pending + trace + audit
  API-->>U: recommendation + trace
```

## 7. Recommendation approval states

Source: [`07-approval.mmd`](07-approval.mmd)

```mermaid
stateDiagram-v2
  [*] --> pending: draft by admin, finops or a team lead (viewer gets 403)
  pending --> approved: approve (owning team lead only)
  pending --> rejected: reject (owning team lead only)
  approved --> executed: carry out (simulated) by admin, finops or owning lead
  rejected --> [*]: a new draft is allowed
  executed --> [*]
  note right of pending
    Other roles get 403, other teams 404.
    Execute before approval gives 409.
  end note
```

## 8. Local deployment (Docker Compose)

Source: [`08-deployment.mmd`](08-deployment.mmd)

```mermaid
flowchart TB
  subgraph HOST["Laptop: docker compose up --build -d"]
    FE["frontend<br/>nginx :8080"]
    BE["backend<br/>uvicorn :8000<br/>runs Alembic + seed on start"]
    DB[("db<br/>pgvector/pgvector:pg16 :5432<br/>volume pgdata")]
    OL["ollama :11434 (internal only)<br/>volume ollama"]
    PULL["ollama-pull<br/>downloads models once"]
    PIPE["pipeline<br/>one-off job, then exits"]
    subgraph S3P["profile s3 (optional)"]
      MINIO["minio :9000 / :9001<br/>S3 stand-in"]
      INIT["s3-init<br/>creates bucket"]
      LAM["lambda :9100<br/>AWS Lambda emulator"]
      PS3["pipeline-s3"]
    end
  end
  INIT --> MINIO
  LAM --> MINIO
  PS3 --> MINIO
  PS3 --> DB
  PIPE --> DB
  FE --> BE
  BE --> DB
  BE --> OL
  PULL --> OL
```

## 9. Main user journey (sequence)

Source: [`09-user-journey.mmd`](09-user-journey.mmd)

```mermaid
sequenceDiagram
  autonumber
  actor F as FinOps analyst
  actor L as Owning team lead
  participant UI as Web app
  participant API as FastAPI
  participant AG as Agent
  participant DB as PostgreSQL
  F->>UI: Sign in
  UI->>API: POST /auth/login
  API-->>UI: JWT + role
  F->>UI: Open Anomalies
  UI->>API: GET /anomalies
  API->>DB: rows in the user's team scope
  API-->>UI: anomalies with expected cost
  F->>UI: Draft a recommendation
  UI->>API: POST /recommendations/{anomaly_id}/draft
  API->>AG: investigate with 4 tools
  AG-->>API: proposal + step trace
  API->>DB: save pending + audit row
  L->>UI: Open Approvals
  UI->>API: POST /recommendations/{id}/approve
  API->>API: check role and team (else 403 or 404)
  API->>DB: approved + audit row, one transaction
  F->>UI: Carry out (simulated)
  UI->>API: POST /recommendations/{id}/execute
  API->>DB: executed + audit row
  API-->>UI: savings totals on the Dashboard
```

## 10. Data flow

Source: [`10-data-flow.mmd`](10-data-flow.mmd)

```mermaid
flowchart LR
  EXP["Billing exports<br/>AWS-like, Azure-like,<br/>or a FOCUS file"] -->|"CSV"| PIPE["Pipeline<br/>Bronze, Silver, Gold"]
  USE["Daily CPU and<br/>memory usage"] -->|"CSV"| PIPE
  PIPE -->|"publish"| PG[("PostgreSQL")]
  POL["6 policy files"] -->|"22 sections"| EMB["Ollama<br/>embeddings"]
  EMB -->|"vectors"| PG
  PG -->|"rows, vectors"| API["FastAPI"]
  API <-->|"prompt, reply"| LLM["Ollama<br/>qwen3:1.7b"]
  API -->|"JSON"| UI["Web app"]
  UI -->|"questions, decisions"| API
  API -->|"drafts, decisions,<br/>audit rows"| PG
```

## 11. Agent graph (LangGraph nodes)

Source: [`11-agent-graph.mmd`](11-agent-graph.mmd)

```mermaid
flowchart LR
  S(["start"]) --> C{"check<br/>time and turn limit"}
  C -->|"within limits"| M["model<br/>picks tools"]
  M -->|"tool calls"| T["tools<br/>run and record"]
  T --> C
  M -->|"no more calls"| F["fill<br/>run skipped tools"]
  C -->|"limit reached"| F
  F --> D["decide<br/>fixed rules"]
  D --> E["explain<br/>model writes text"]
  E --> Z(["pending draft"])
```
