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
flowchart TB
  PAGES["frontend/src/pages/*Page.jsx<br/>built from components/"]
  APIJS["frontend/src/api.js<br/>fetch + JWT"]
  AU["app/auth.py<br/>roles, team scope"]
  R["app/routers/<br/>9 domains"]
  SC["app/schemas/<br/>Pydantic"]
  SPOL["app/services/policy.py<br/>index and search"]
  SOTH["app/services/<br/>costs.py, anomalies.py, budgets.py,<br/>audit.py, pipeline.py, auth.py"]
  SREC["app/services/<br/>recommendations.py, agent_tools.py<br/>(policy search: services/policy.py)"]
  POL["ai/policy.py<br/>22 chunks"]
  RAGM["ai/rag.py<br/>3 gates"]
  M["app/models.py<br/>SQLAlchemy"]
  AGM["ai/agent.py<br/>LangGraph"]
  REC["ai/recommend.py<br/>fixed rules"]
  DB[("PostgreSQL<br/>+ pgvector")]
  LLM["ai/llm.py<br/>Ollama client"]
  OL["Ollama<br/>qwen3:1.7b, nomic-embed-text"]
  PAGES --> APIJS
  APIJS -->|"HTTP"| R
  AU <-->|"Step 1: who?<br/>which team?"| R
  R <-->|"Step 2:<br/>valid data?"| SC
  R -->|"Step 3, flow B:<br/>policy question"| SPOL
  R -->|"Step 3, flow A:<br/>normal pages"| SOTH
  R -->|"Step 3, flow C:<br/>recommendation,<br/>later the approval"| SREC
  SPOL -->|"first time:<br/>cut policies"| POL
  SPOL -->|"B1: embed<br/>the question"| LLM
  SPOL -->|"B3: answer<br/>from these"| RAGM
  SPOL -->|"B2: find the<br/>4 closest"| M
  SOTH -->|"A1: read<br/>or save"| M
  SREC -->|"C3: get evidence<br/>C6: save as pending"| M
  SREC <-->|"C1: start,<br/>run its tools"| AGM
  SREC -->|"C4: choose<br/>the action"| REC
  M --> DB
  DB ~~~ LLM
  RAGM -->|"B4: write<br/>and check"| LLM
  AGM -->|"C2: what to check?<br/>C5: explain"| LLM
  LLM -->|"HTTP"| OL
  linkStyle 5,11 stroke:#1F5FBF,stroke-width:2.5px
  linkStyle 4,7,8,9,10,17 stroke:#0B8A5F,stroke-width:2.5px
  linkStyle 6,12,13,14,18 stroke:#D9730D,stroke-width:2.5px
  classDef a fill:#E3EDFB,stroke:#1F5FBF,color:#142B4F
  classDef b fill:#DDF3EA,stroke:#0B8A5F,color:#142B4F
  classDef c fill:#FCEBDA,stroke:#D9730D,color:#142B4F
  class SOTH a
  class SPOL,POL,RAGM b
  class SREC,AGM,REC c
```

## 3. Database ER diagram (all tables)

Source: [`03-er.mmd`](03-er.mmd)

Solid lines are real foreign keys. Dotted lines are logical links that the database does not enforce.

```mermaid
erDiagram
  teams |o--o{ users : "team_id (FK, optional)"
  teams ||--o{ budgets : "team_id (FK)"
  users ||--o{ audit_log : "user_id (FK)"
  users ||--o{ recommendations : "created_by (FK)"
  users |o--o{ recommendations : "decided_by, executed_by (FK, optional)"
  users |o--o{ cost_anomalies : "status_updated_by (FK, optional)"
  teams |o..o{ daily_team_cost : "team (or untagged)"
  billing_focus }|..|| daily_team_cost : "summed into"
  daily_team_cost }|..o| cost_anomalies : "detected from"
  cost_anomalies |o..o{ recommendations : "anomaly_id"
  resource_usage }o..o{ recommendations : "usage evidence"
  policy_chunks }o..o{ recommendations : "policy evidence"
  pipeline_runs }o..o{ dq_results : "same period"
  teams {
    varchar id PK
    varchar name
    varchar cost_center UK
  }
  users {
    int id PK
    varchar email UK
    varchar full_name
    varchar password_hash "Argon2 hash"
    varchar role "admin, finops, team_lead, viewer"
    varchar team_id FK
    bool is_active
    timestamptz created_at
  }
  budgets {
    int id PK
    varchar team_id FK
    date month
    numeric amount
    varchar currency
  }
  audit_log {
    bigint id PK
    timestamptz created_at
    int user_id FK
    varchar action
    varchar entity_type
    varchar entity_id
    jsonb old_value
    jsonb new_value
    text note
  }
  recommendations {
    int id PK
    varchar anomaly_id
    varchar team
    varchar provider
    varchar service_name
    varchar resource_id
    varchar action
    varchar current_size
    varchar target_size
    numeric estimated_savings
    varchar savings_period
    text savings_basis
    text explanation
    jsonb evidence
    varchar status "pending, approved, rejected, executed"
    int created_by FK
    timestamptz created_at
    int decided_by FK
    timestamptz decided_at
    text decision_note
    int executed_by FK
    timestamptz executed_at
  }
  cost_anomalies {
    varchar anomaly_id PK
    date usage_date
    varchar day_type
    varchar provider
    varchar team
    varchar environment
    varchar cost_center
    varchar service_name
    varchar service_category
    numeric actual_cost
    numeric expected_cost
    numeric baseline_std
    numeric cost_delta
    numeric z_score
    varchar severity "medium, high, critical"
    varchar period
    varchar status "open, acknowledged, resolved"
    text note
    int status_updated_by FK
    timestamptz status_updated_at
  }
  daily_team_cost {
    bigint id PK
    date usage_date
    varchar provider
    varchar team
    varchar environment
    varchar cost_center
    varchar service_name
    varchar service_category
    numeric billed_cost
    numeric effective_cost
    int line_count
    varchar period
  }
  billing_focus {
    bigint id PK
    varchar line_item_id
    varchar provider
    varchar provider_name
    varchar billing_account_id
    varchar sub_account_id
    timestamptz charge_period_start
    timestamptz charge_period_end
    varchar charge_category
    varchar charge_description
    varchar service_name
    varchar service_category
    varchar resource_id
    varchar region_id
    numeric consumed_quantity
    varchar consumed_unit
    numeric billed_cost
    numeric effective_cost
    varchar billing_currency
    jsonb tags
    varchar x_team
    varchar x_environment
    varchar x_cost_center
    varchar x_source_file
    varchar period
  }
  resource_usage {
    bigint id PK
    varchar provider
    varchar resource_id
    date usage_date
    varchar size
    float cpu_avg_pct
    float cpu_p95_pct
    float memory_avg_pct
    float hours_running
    varchar period
  }
  policy_chunks {
    int id PK
    varchar doc_id
    varchar doc_title
    varchar section
    text content
    varchar corpus_hash
    vector embedding "768 numbers"
  }
  pipeline_runs {
    varchar run_id PK
    varchar period
    varchar providers
    bool generate
    varchar status
    timestamptz started_at
    timestamptz finished_at
    float duration_seconds
    text error
    jsonb stages
  }
  dq_results {
    int id PK
    varchar check_name
    varchar provider
    varchar period
    varchar severity
    varchar status
    int failed_rows
    int total_rows
    text details
    timestamptz run_at
  }
```

## 3a. ER detail: application tables

Source: [`03a-er-application.mmd`](03a-er-application.mmd)

```mermaid
erDiagram
  teams |o--o{ users : "team_id (optional)"
  teams ||--o{ budgets : "team_id"
  users ||--o{ audit_log : "user_id"
  users ||--o{ recommendations : "creates"
  users |o--o{ recommendations : "decides, executes"
  users |o--o{ cost_anomalies : "status_updated_by (optional)"
  cost_anomalies |o..o{ recommendations : "anomaly_id"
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
    varchar status
    int created_by FK
    int decided_by FK
    int executed_by FK }
```

## 3b. ER detail: data and AI tables

Source: [`03b-er-data.mmd`](03b-er-data.mmd)

```mermaid
erDiagram
  billing_focus }|..|| daily_team_cost : "summed into"
  daily_team_cost }|..o| cost_anomalies : "detected from"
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
    T->>DB: read costs, usage or policies
    DB-->>T: rows
    T-->>AG: result
  end
  AG->>T: run any skipped tool
  T-->>AG: result
  AG->>AG: rules pick action + saving
  AG->>LLM: explain from evidence
  LLM-->>AG: explanation
  AG-->>API: proposal + explanation + trace
  API->>DB: save pending + trace + audit row
  DB-->>API: saved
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
  Note over F,DB: A. Sign in
  F->>UI: Sign in
  UI->>API: POST /auth/login
  API->>DB: find the user
  DB-->>API: user row
  API-->>UI: password is correct: JWT + role
  Note over F,DB: B. See the anomalies
  F->>UI: Open Anomalies
  UI->>API: GET /anomalies
  API->>DB: read anomalies in the user's team scope
  DB-->>API: anomaly rows
  API-->>UI: anomalies with expected cost
  Note over F,DB: C. Ask the agent
  F->>UI: Draft a recommendation
  UI->>API: POST /recommendations/{anomaly_id}/draft
  API->>AG: investigate with 4 tools
  AG-->>API: proposal + step trace
  API->>DB: save as pending + audit row
  DB-->>API: saved
  API-->>UI: recommendation, status pending
  Note over F,DB: D. The owning team lead signs in and decides
  L->>UI: Approve on Approvals page
  UI->>API: POST /recommendations/{id}/approve
  API->>API: check role and team (else 403 or 404)
  API->>DB: approved + audit row, one transaction
  DB-->>API: saved
  API-->>UI: status approved
  Note over F,DB: E. Carry it out (simulated: no real cloud is changed)
  F->>UI: Carry out
  UI->>API: POST /recommendations/{id}/execute
  API->>DB: executed + audit row, one transaction
  DB-->>API: saved
  API-->>UI: status executed, now counted in savings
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
