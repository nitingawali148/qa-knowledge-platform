<div align="center">

# 🧭 QA Knowledge Platform

**A searchable QA knowledge base, cited AI answers, AI agents for everyday QA work, and DeepEval quality gates that grade every AI answer in the UI and in CI.**

[![DeepEval quality gate](https://github.com/nitingawali148/qa-knowledge-platform/actions/workflows/deepeval-ci.yml/badge.svg)](https://github.com/nitingawali148/qa-knowledge-platform/actions/workflows/deepeval-ci.yml)
[![Backend integration gate](https://github.com/nitingawali148/qa-knowledge-platform/actions/workflows/backend-integration.yml/badge.svg)](https://github.com/nitingawali148/qa-knowledge-platform/actions/workflows/backend-integration.yml)
[![Frontend](https://github.com/nitingawali148/qa-knowledge-platform/actions/workflows/frontend-ci.yml/badge.svg)](https://github.com/nitingawali148/qa-knowledge-platform/actions/workflows/frontend-ci.yml)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-4-06B6D4?logo=tailwindcss&logoColor=white)
![DeepEval](https://img.shields.io/badge/DeepEval-4.x-7C3AED)
![LLMs](https://img.shields.io/badge/LLMs-Groq_·_Gemini_·_NVIDIA-DB2777)

[Features](#-features) · [Screenshots](#-screenshots) · [Architecture](#%EF%B8%8F-architecture) · [Quick start](#-quick-start) · [Testing](#-testing) · [CI/CD](#-cicd) · [Deploy](DEPLOY.md)

<img src="docs/screenshots/dashboard.png" alt="QA Knowledge Platform dashboard" width="100%">

</div>

---

## 📑 Table of contents

- [Why this exists](#-why-this-exists)
- [Features](#-features)
- [Screenshots](#-screenshots)
- [Architecture](#%EF%B8%8F-architecture)
- [Quick start](#-quick-start)
- [Configuration](#%EF%B8%8F-configuration)
- [Testing](#-testing)
- [CI/CD](#-cicd)
- [Deployment](#%EF%B8%8F-deployment)
- [API reference](#-api-reference)
- [Project structure](#-project-structure)
- [Wiring in your own chatbot or RAG system](#-wiring-in-your-own-chatbot-or-rag-system)
- [Contributing](#-contributing)

---

## 🎯 Why this exists

AI assistants rarely fail loudly. They fail with answers that **read fine and are wrong**. This platform both *produces* QA answers (a knowledge base, Ask AI, agents) and *grades* them with DeepEval, so the mistakes get caught.

| 🧑‍💼 Manual QA: the quiet mistake | 🤖 Automation: the confident invention |
|---|---|
| A chatbot says the deductible is **$5,000 instead of $500**, or invents an "acts of God" exclusion. A human reviewer skimming transcripts misses it. | `assert "mTLS" in response` passes an answer that invents a `MESH_TLS_MODE=strict` flag and a config path. |
| **G-Eval rubric** checks every answer against the policy text: score **0.0 → FAIL**, *"incorrectly claims the deductible is $5,000 … a critical error"* | **Faithfulness** checks every claim against the docs: relevancy 1.0, faithfulness **0.0 → FAIL** |

Results on this repo's golden datasets, which contain **planted regressions on purpose**:

| Case | Metric | Expected | Result |
|---|---|:---:|:---:|
| `comprehensive-storm-tree-branch` | G-Eval ≥ 0.7 | ✅ pass | 1.0 · PASS |
| `regression-deductible-drift` ($500 → $5,000) | G-Eval ≥ 0.7 | ❌ fail | 0.0 · FAIL |
| `regression-acts-of-god-exclusion` | G-Eval ≥ 0.7 | ❌ fail | 0.0 · FAIL |
| `collision-vs-comprehensive-confusion` | G-Eval ≥ 0.7 | ❌ fail | 0.0 · FAIL |
| `mtls-config` (correct) | Relevancy ≥ 0.8 · Faithfulness ≥ 0.85 | ✅ pass | 1.0 / 1.0 · PASS |
| `mtls-config-hallucinated` | Relevancy ≥ 0.8 · Faithfulness ≥ 0.85 | ❌ fail | 1.0 / **0.0** · FAIL |
| `retry-policy-off-topic` | Relevancy ≥ 0.8 · Faithfulness ≥ 0.85 | ❌ fail | 0.0 / 0.0 · FAIL |

> [!NOTE]
> A test passes when the judge's verdict **matches** the case's `expected_verdict`. A green suite means *the gate catches what it should and lets through what it should*. A FAIL on a planted case means the gate works.

---

## ✨ Features

```mermaid
mindmap
  root((QA Knowledge Platform))
    📥 Knowledge base
      PDF, Word, Excel, CSV, JSON, Markdown, code
      Recursive chunking, 500 and 100 tokens
      NVIDIA or Gemini embeddings, offline fallback
      Hybrid search, dense + BM25
    💬 Ask AI
      Answers only from retrieved sources
      Numbered citations
      Verify with DeepEval button
    🤖 8 QA agents
      Test cases and Gherkin
      Bug reports and test plans
      API tests and test data
      Automation code review
      Requirement ambiguities
    ✅ Quality gates
      G-Eval rubric
      Answer Relevancy
      Faithfulness
      Golden datasets with planted regressions
    🛡️ Platform
      Provider fallback chain with cooldowns
      Per-client and global rate limits
      Shared-secret proxy, no keys in the browser
      Dashboard, history, audit log
```

| | Feature | What it does |
|---|---|---|
| 📥 | **Ingest** | Drag-and-drop PDF, DOCX, XLSX, CSV, JSON, Markdown and code. Files are parsed, split into 500-token chunks with 100-token overlap, embedded into 1024-d vectors, and de-duplicated by SHA-256. |
| 🔎 | **Explorer** | Hybrid (dense + BM25), dense-only or BM25-only search, with document and file-type filters. If the embedder is down, search falls back to BM25 instead of failing. |
| 💬 | **Ask AI** | Answers *only* from retrieved chunks, with `[n]` citations and the exact sources shown. **Verify with DeepEval** grades the answer for relevancy and faithfulness on the spot. |
| 🤖 | **AI agents** | Test-case generator, Gherkin/BDD writer, bug-report writer, test-plan generator, API-test generator, automation-code reviewer, test-data generator, requirement-ambiguity analyzer. Most can ground their output in the knowledge base. |
| 🚗 | **Manual QA** | Pick a golden case or write your own, edit the G-Eval rubric steps, run one check or the whole regression suite. |
| 📚 | **Automation / CI** | RAG relevancy + faithfulness checks shown next to the string-match assertion they replace, plus copy-paste CI JSON and a curl command. |
| 📊 | **Dashboard & logs** | KPIs, run history with per-case scores and the judge used, an audit log of every action, and a settings view of the provider chain and your remaining quota. |
| 🔁 | **Resilient LLM layer** | One OpenAI-compatible client walks Groq → Gemini → NVIDIA → Cohere → Mistral. A provider that returns 429 or 503 is cooled down and skipped. Every result names the model that produced it. |

---

## 📸 Screenshots

All screenshots are from a local run of this repo, with real judge calls.

### Dashboard
<img src="docs/screenshots/dashboard.png" alt="Dashboard with KPIs and recent activity" width="100%">

<table>
  <tr>
    <td width="50%" valign="top">
      <b>🚗 Manual QA: G-Eval regression suite</b><br>
      Planted regressions FAIL as expected, so the gate reports <b>GATE OK</b>.<br><br>
      <img src="docs/screenshots/manual-qa-suite.png" alt="Manual QA regression suite results">
    </td>
    <td width="50%" valign="top">
      <b>📚 Automation: RAG relevancy + faithfulness suite</b><br>
      The hallucinated mTLS answer is caught by faithfulness, so CI reports <b>CI GREEN</b>.<br><br>
      <img src="docs/screenshots/automation-suite.png" alt="Automation RAG regression suite results">
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <b>💬 Explorer: Ask AI with citations + DeepEval verification</b><br>
      The gate graded the platform's own answer: faithful (1.00), but it added an unasked-for glass-repair detail, so relevancy scored 0.67 &lt; 0.8 and it <b>FAILS</b>.<br><br>
      <img src="docs/screenshots/explorer-ask-ai.png" alt="Ask AI answer with citations and DeepEval verdict">
    </td>
    <td width="50%" valign="top">
      <b>🤖 AI agent: test cases grounded in the knowledge base</b><br><br>
      <img src="docs/screenshots/ai-agent.png" alt="Test case generator agent output">
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <b>📄 Documents & chunks</b><br><br>
      <img src="docs/screenshots/documents.png" alt="Knowledge base documents">
    </td>
    <td width="50%" valign="top">
      <b>🕘 Run history</b><br><br>
      <img src="docs/screenshots/run-history.png" alt="Run history">
    </td>
  </tr>
  <tr>
    <td colspan="2" valign="top">
      <b>⚙️ Settings: provider chain, thresholds and quota</b><br><br>
      <img src="docs/screenshots/settings.png" alt="Settings page with provider chain" width="100%">
    </td>
  </tr>
</table>

---

## 🏗️ Architecture

### System overview

```mermaid
flowchart LR
    U(["👩‍💻 QA engineer<br/>browser"]):::client

    subgraph FE["🖥️ Frontend · Next.js 16 · Vercel"]
        P["Pages<br/>Dashboard · Ingest · Explorer<br/>Agents · Manual QA · Automation"]:::fe
        PX["/api/[...path] proxy<br/>adds secret + client IP"]:::fe
    end

    subgraph BE["⚙️ Backend · FastAPI · Render"]
        API["main.py<br/>auth · rate limits · field caps"]:::be
        KB["Knowledge base<br/>dense + BM25 hybrid"]:::kb
        RAG["Ask AI · 8 agents<br/>cited answers"]:::kb
        MET["DeepEval metrics<br/>G-Eval · Relevancy · Faithfulness"]:::eval
        CHAIN["Provider chain<br/>fallback + cooldowns"]:::ai
        ST[("Storage<br/>vectors · BM25 · events")]:::store
    end

    subgraph LLM["🤖 LLM & embedding APIs"]
        GQ["Groq"]:::ai
        GM["Gemini"]:::ai
        NV["NVIDIA NIM"]:::ai
    end

    subgraph CI["🔁 GitHub Actions"]
        T1["deepeval-ci"]:::ci
        T2["backend-integration"]:::ci
    end

    U --> P --> PX
    PX -->|"X-Internal-Api-Key<br/>X-Client-IP"| API
    API --> KB & RAG & MET
    RAG --> KB
    KB --> ST
    RAG & MET --> CHAIN
    CHAIN --> GQ & GM & NV
    KB -.->|embeddings| NV
    T1 -.->|imports metrics.py| MET
    T2 -.->|HTTP| API

    classDef client fill:#E0F2FE,stroke:#0284C7,stroke-width:2px,color:#0C4A6E
    classDef fe fill:#EDE9FE,stroke:#7C3AED,stroke-width:2px,color:#3B0764
    classDef be fill:#DCFCE7,stroke:#16A34A,stroke-width:2px,color:#14532D
    classDef kb fill:#FEF3C7,stroke:#D97706,stroke-width:2px,color:#78350F
    classDef ai fill:#FCE7F3,stroke:#DB2777,stroke-width:2px,color:#831843
    classDef eval fill:#FFE4E6,stroke:#E11D48,stroke-width:2px,color:#881337
    classDef ci fill:#E2E8F0,stroke:#475569,stroke-width:2px,color:#0F172A
    classDef store fill:#CCFBF1,stroke:#0D9488,stroke-width:2px,color:#134E4A
    style FE fill:#F5F3FF,stroke:#7C3AED,stroke-width:1.5px,color:#3B0764
    style BE fill:#F0FDF4,stroke:#16A34A,stroke-width:1.5px,color:#14532D
    style LLM fill:#FDF2F8,stroke:#DB2777,stroke-width:1.5px,color:#831843
    style CI fill:#F8FAFC,stroke:#475569,stroke-width:1.5px,color:#0F172A
```

One backend does two jobs on the same LLM layer:

1. **Knowledge platform**: ingest → chunk → embed → hybrid search → cited answers and agent output.
2. **Quality gates**: DeepEval metrics grade the golden datasets' fixture answers *and* the platform's own live answers.

The pytest suites import `backend/metrics.py` directly, so the UI, the API and CI grade with **the same code and the same judge chain**.

### Request lifecycle: running a regression suite

```mermaid
sequenceDiagram
    autonumber
    actor U as QA engineer
    participant FE as Next.js page
    participant PX as /api proxy
    participant API as FastAPI
    participant RL as Rate limiter
    participant M as DeepEval metrics
    participant LLM as Provider chain

    U->>FE: Click "Run Full Regression Suite"
    FE->>PX: POST /api/evaluate/rag/batch (same origin, no secrets)
    PX->>API: forward + X-Internal-Api-Key + X-Client-IP
    rect rgba(124, 58, 237, 0.12)
        API->>API: verify key (401 if wrong)
        API->>RL: check_and_record_many(client, 3)
    end
    alt not enough quota for the whole batch
        RL-->>FE: 429 + Retry-After, nothing runs
    else quota reserved for all 3 cases
        rect rgba(22, 163, 74, 0.12)
            loop each case, 2 workers
                par in parallel
                    M->>LLM: Answer Relevancy
                and
                    M->>LLM: Faithfulness
                end
                LLM-->>M: score + reason + judge name
            end
        end
        API->>API: append to events.jsonl
        API-->>FE: passed, matched_expected, all_matched
        FE-->>U: CI GREEN / CI RED table
    end
```

### Knowledge base: ingest → retrieve → answer → verify

```mermaid
flowchart LR
    subgraph ING["📥 Ingest"]
        direction LR
        F["Files<br/>PDF · DOCX · XLSX<br/>CSV · JSON · MD · code"]:::client --> PR["Parse<br/>parsers.py"]:::kb
        PR --> CH["Chunk<br/>500 tokens · 100 overlap"]:::kb
        CH --> EM["Embed passages<br/>1024-d vectors"]:::ai
        EM --> IDX[("Index<br/>vectors.npy + BM25")]:::store
    end

    subgraph ASK["💬 Ask AI"]
        direction LR
        Q["Question"]:::client --> QE["Embed query"]:::ai
        QE --> HY["Hybrid rank<br/>0.6 · dense + 0.4 · BM25"]:::kb
        HY --> FL["Keep hits scoring<br/>at least 15% of the best"]:::kb
        FL --> AN["LLM answer<br/>with [n] citations"]:::ai
        AN --> VF["Verify with DeepEval<br/>relevancy + faithfulness"]:::eval
    end

    IDX -.->|search| HY

    classDef client fill:#E0F2FE,stroke:#0284C7,stroke-width:2px,color:#0C4A6E
    classDef kb fill:#FEF3C7,stroke:#D97706,stroke-width:2px,color:#78350F
    classDef ai fill:#FCE7F3,stroke:#DB2777,stroke-width:2px,color:#831843
    classDef eval fill:#FFE4E6,stroke:#E11D48,stroke-width:2px,color:#881337
    classDef store fill:#CCFBF1,stroke:#0D9488,stroke-width:2px,color:#134E4A
    style ING fill:#FFFBEB,stroke:#D97706,stroke-width:1.5px,color:#78350F
    style ASK fill:#FFF1F2,stroke:#E11D48,stroke-width:1.5px,color:#881337
```

Embeddings never fall back per call, because one index must stay in one vector space. If the configured embedder changes, the store re-embeds everything in the background. If the query can't be embedded, search returns BM25-only results marked `degraded`.

### Provider fallback chain

```mermaid
flowchart LR
    CALL(["LLM call<br/>judge or generate"]):::client --> GROQ

    subgraph GROQ["⚡ Groq"]
        direction TB
        g1["gpt-oss-120b<br/>primary"]:::ai
        g2["gpt-oss-20b<br/>separate daily bucket"]:::ai
        g1 --> g2
    end
    subgraph GEM["✨ Google Gemini"]
        direction TB
        m1["gemini-3.8-flash"]:::ai
        m2["gemini-3.5-flash-lite"]:::ai
        m1 --> m2
    end
    subgraph NV["🟩 NVIDIA NIM"]
        direction TB
        n1["nemotron · key 1"]:::ai
        n2["nemotron · key 2"]:::ai
        n1 --> n2
    end
    subgraph OPT["➕ Optional"]
        direction TB
        c1["Cohere"]:::opt
        c2["Mistral"]:::opt
        c1 --> c2
    end

    GROQ -->|on error| GEM -->|on error| NV -->|on error| OPT
    OPT -->|all failed| ERR(["HTTP 502<br/>lists each error"]):::bad

    classDef client fill:#E0F2FE,stroke:#0284C7,stroke-width:2px,color:#0C4A6E
    classDef ai fill:#FCE7F3,stroke:#DB2777,stroke-width:2px,color:#831843
    classDef opt fill:#F1F5F9,stroke:#94A3B8,stroke-width:2px,stroke-dasharray:5 3,color:#334155
    classDef bad fill:#FECACA,stroke:#B91C1C,stroke-width:2px,color:#450A0A
    style GROQ fill:#FFF7ED,stroke:#EA580C,stroke-width:1.5px,color:#7C2D12
    style GEM fill:#EFF6FF,stroke:#2563EB,stroke-width:1.5px,color:#1E3A8A
    style NV fill:#F0FDF4,stroke:#16A34A,stroke-width:1.5px,color:#14532D
    style OPT fill:#F8FAFC,stroke:#94A3B8,stroke-width:1.5px,color:#334155
```

What happens on each provider call:

```mermaid
flowchart TD
    A["Call provider"]:::ai --> B{"Response"}:::kb
    B -->|200 OK| C["Return result<br/>+ judge name"]:::ok
    B -->|429 rate limit| D["Cool down for the reported<br/>retry time, max 15 min"]:::warn
    B -->|503 or timeout| E["Cool down 30 s"]:::warn
    B -->|other error| F["Skip, no cooldown"]:::warn
    D & E & F --> G["Next provider<br/>ready ones first, cooling ones last"]:::ai
    G --> A

    classDef ai fill:#FCE7F3,stroke:#DB2777,stroke-width:2px,color:#831843
    classDef kb fill:#FEF3C7,stroke:#D97706,stroke-width:2px,color:#78350F
    classDef ok fill:#BBF7D0,stroke:#15803D,stroke-width:2px,color:#052E16
    classDef warn fill:#FFEDD5,stroke:#EA580C,stroke-width:2px,color:#7C2D12
```

- A link exists only if its API key is set. With only `GROQ_API_KEY`, the "chain" is a single provider.
- Each DeepEval metric falls back on its own, so relevancy and faithfulness in one check can be judged by different providers.
- The client uses `max_retries=0`: the chain *is* the retry strategy.
- An empty reply, or a model stuck in a loop (one character repeated 300+ times), counts as a provider failure and moves to the next link.

### How a quality gate decides

```mermaid
flowchart TD
    C["Golden case<br/>input · context · actual_output<br/>expected_verdict"]:::client --> M["DeepEval metric<br/>judged via the provider chain"]:::eval
    M --> S{"score ≥ threshold?"}:::kb
    M -->|every provider failed| X["⚠️ error: no verdict"]:::warn
    S -->|yes| P["verdict = pass"]:::ok
    S -->|no| F["verdict = fail"]:::bad
    P & F --> E{"verdict matches<br/>expected_verdict?"}:::kb
    E -->|yes| G["✅ Test passes<br/>the gate works"]:::ok
    E -->|no| R["❌ Test fails<br/>gate or model regressed"]:::bad
    X --> R

    classDef client fill:#E0F2FE,stroke:#0284C7,stroke-width:2px,color:#0C4A6E
    classDef eval fill:#FFE4E6,stroke:#E11D48,stroke-width:2px,color:#881337
    classDef kb fill:#FEF3C7,stroke:#D97706,stroke-width:2px,color:#78350F
    classDef ok fill:#BBF7D0,stroke:#15803D,stroke-width:2px,color:#052E16
    classDef bad fill:#FECACA,stroke:#B91C1C,stroke-width:2px,color:#450A0A
    classDef warn fill:#FFEDD5,stroke:#EA580C,stroke-width:2px,color:#7C2D12
```

A case the judge couldn't score is an **error, never a FAIL**. Otherwise a provider outage would "match" every expected-fail case and turn the gate green without checking anything.

More detail: [`ARCHITECTURE.md`](ARCHITECTURE.md). There is also a one-page visual summary in [`overview.html`](overview.html); open it in a browser.

---

## 🚀 Quick start

**Prerequisites:** Python 3.12+, Node.js 20+ (CI uses 22), and at least one judge key. [Groq's free tier](https://console.groq.com/keys) works.

### 1. Backend

```bash
git clone https://github.com/nitingawali148/qa-knowledge-platform.git
cd qa-knowledge-platform

python -m venv venv
venv\Scripts\activate                # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt

cp .env.example .env                 # fill in GROQ_API_KEY (+ optional keys) and INTERNAL_API_SECRET
cd backend
uvicorn main:app --reload --port 8000
```

### 2. Frontend (second terminal)

```bash
cd frontend
cp .env.example .env.local           # same INTERNAL_API_SECRET as the backend
npm install
npm run dev                          # → http://localhost:3000
```

### 3. Try it

1. Open **Ingest** and drop in the files from [`samples/`](samples/): an auto policy, a service-mesh manual and a QA test strategy.
2. In **Explorer**, ask *"If I hit a deer, which coverage applies and what is the deductible?"*, then click **Verify with DeepEval**.
3. In **Manual QA** and **Automation**, click **Run Full Regression Suite**.

> [!TIP]
> No embedding key? Set `EMBEDDING_PROVIDER=local` to use the offline hashing embedder. Hybrid search still works, with BM25 doing most of the work.

---

## ⚙️ Configuration

All settings are environment variables. [`.env.example`](.env.example) lists every one with its default. The backend reads `backend/.env` and then the root `.env`, and real environment variables take precedence.

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | — | Primary judge and generator |
| `GEMINI_API_KEY` | — | Fallback judge (2 models) and fallback embedder |
| `NVIDIA_API_KEY`, `NVIDIA_API_KEY_2` | — | Fallback judge and default embedder; a 2nd key is a 2nd quota |
| `COHERE_API_KEY`, `MISTRAL_API_KEY` | — | Optional extra fallbacks |
| `INTERNAL_API_SECRET` | — | Shared by the proxy and backend. **Required in production** |
| `RATE_LIMIT_PER_CLIENT_PER_HOUR` / `RATE_LIMIT_GLOBAL_DAILY` | `40` / `600` | Abuse limits on every LLM-costing route |
| `INSURANCE_THRESHOLD` | `0.7` | G-Eval pass mark |
| `RELEVANCY_THRESHOLD` / `FAITHFULNESS_THRESHOLD` | `0.8` / `0.85` | RAG gate pass marks |
| `EMBEDDING_PROVIDER` | `auto` | `auto` · `nvidia` · `gemini` · `local` |
| `CHUNK_SIZE_TOKENS` / `CHUNK_OVERLAP_TOKENS` | `500` / `100` | Chunking |
| `HYBRID_ALPHA` | `0.6` | Weight of dense vs BM25 |
| `STORAGE_DIR` | `backend/storage` | Knowledge-base index and activity log |

Frontend (`frontend/.env.local`, server-side only): `BACKEND_URL` and `INTERNAL_API_SECRET`.

**About the thresholds:** G-Eval uses **0.7**, calibrated by starting permissive and tightening to where good answers cluster. Relevancy **0.8** and faithfulness **0.85** are strict because a hallucinated internal doc is a high-cost failure. Faithfulness runs with `penalize_ambiguous_claims=True`: by default DeepEval only penalizes claims that *contradict* the context, and it scored the invented-flag answer 1.0.

---

## 🧪 Testing

```mermaid
pie showData title 40 tests
    "Unit tests (offline)" : 22
    "API integration (live server)" : 10
    "DeepEval suites (real judge)" : 8
```

```bash
pytest backend/tests/test_unit.py -q                     # offline: chunker, BM25, store, parsers, rate limiter, API auth and caps
pytest tests -v -s                                       # DeepEval suites with real judge calls (needs a key in .env)
pytest tests/test_insurance_chatbot.py -k regression-deductible-drift -s   # one case, with the judge's reasoning
./run_tests.sh        # or .\run_tests.ps1 on Windows: unit tests + DeepEval suites

# Integration tests against a running backend (this is what CI runs):
API_BASE_URL=http://127.0.0.1:8000 INTERNAL_API_SECRET=<secret> pytest backend/tests/test_api_integration.py -v

# Frontend
cd frontend && npm run lint && npm run build
```

The integration rate-limit test assumes the server runs with `RATE_LIMIT_PER_CLIENT_PER_HOUR=5`, as in CI.

> [!IMPORTANT]
> Judge scores vary between runs, especially on small free models and when the chain hands a metric to a different provider. That is why the golden cases are clear-cut, why every result reports which `judge` answered, and why the default rubric is written as explicit evaluation steps.

---

## 🔁 CI/CD

```mermaid
flowchart LR
    T(["Pull request<br/>nightly · manual"]):::client --> W1 & W2
    TF(["PR touching frontend/**"]):::client --> W3

    W1["deepeval-ci.yml"]:::ci --> U1["Unit tests<br/>22, offline"]:::be --> D1["DeepEval suites<br/>8 cases, real judge"]:::eval
    W2["backend-integration.yml<br/>backend/** · data/**"]:::ci --> S2["Start uvicorn<br/>limit 5/hour"]:::be --> I2["10 API tests<br/>auth · caps · 429 · suites · KB"]:::eval
    W3["frontend-ci.yml"]:::ci --> L3["npm ci · lint · build"]:::fe

    D1 & I2 & L3 --> G{"All green?"}:::kb
    G -->|yes| OK(["✅ Ready to merge"]):::ok
    G -->|no| NO(["❌ Blocked"]):::bad

    classDef client fill:#E0F2FE,stroke:#0284C7,stroke-width:2px,color:#0C4A6E
    classDef ci fill:#E2E8F0,stroke:#475569,stroke-width:2px,color:#0F172A
    classDef be fill:#DCFCE7,stroke:#16A34A,stroke-width:2px,color:#14532D
    classDef fe fill:#EDE9FE,stroke:#7C3AED,stroke-width:2px,color:#3B0764
    classDef eval fill:#FFE4E6,stroke:#E11D48,stroke-width:2px,color:#881337
    classDef kb fill:#FEF3C7,stroke:#D97706,stroke-width:2px,color:#78350F
    classDef ok fill:#BBF7D0,stroke:#15803D,stroke-width:2px,color:#052E16
    classDef bad fill:#FECACA,stroke:#B91C1C,stroke-width:2px,color:#450A0A
```

| Workflow | What it tests | Trigger |
|---|---|---|
| [`deepeval-ci.yml`](.github/workflows/deepeval-ci.yml) | Offline unit tests, then the DeepEval suites with the real judge chain | Every PR, nightly, manual |
| [`backend-integration.yml`](.github/workflows/backend-integration.yml) | Starts `uvicorn` and tests the live API: auth, field caps, atomic batch 429, both suites, KB ingest/search | PRs touching `backend/**` or `data/**`, nightly, manual |
| [`frontend-ci.yml`](.github/workflows/frontend-ci.yml) | `npm ci`, lint, production build | PRs touching `frontend/**`, manual |

**Repository secrets** (*Settings → Secrets and variables → Actions*): `GROQ_API_KEY`, plus optionally `GEMINI_API_KEY`, `NVIDIA_API_KEY` and `NVIDIA_API_KEY_2`. CI uses the offline embedder and a throwaway internal secret, so nothing else is needed.

---

## ☁️ Deployment

| Part | Host | Key settings |
|---|---|---|
| Backend | **Render** via [`render.yaml`](render.yaml) | Root `backend`; judge keys; generated `INTERNAL_API_SECRET`; add a persistent disk + `STORAGE_DIR` to keep the knowledge base across deploys |
| Frontend | **Vercel** | Root `frontend`; `BACKEND_URL` + the same `INTERNAL_API_SECRET` (never `NEXT_PUBLIC_`) |

Step-by-step instructions, limits (Vercel's ~4.5 MB upload body, cold starts, in-memory rate limits) and troubleshooting are in **[`DEPLOY.md`](DEPLOY.md)**.

---

## 📡 API reference

The browser calls these through the Next.js proxy. Every `POST`/`DELETE` needs `X-Internal-Api-Key`.

| Method | Path | Quota | Description |
|---|---|:---:|---|
| `GET` | `/health` | — | DeepEval loaded, provider count, embedder |
| `GET` | `/api/config` · `/api/dashboard` | — | Settings, chain, cooldowns, your remaining quota · KPIs |
| `GET` | `/api/golden-dataset` · `/api/rag-dataset` | — | The server's golden datasets |
| `POST` | `/api/evaluate/insurance` | 1 | One G-Eval check (custom steps/threshold optional) |
| `POST` | `/api/evaluate/insurance/batch` | n | Whole golden dataset, all-or-nothing quota |
| `POST` | `/api/evaluate/rag` | 1 | Relevancy + faithfulness for `{query, context[], actual_output}` |
| `POST` | `/api/evaluate/rag/batch` | n | Whole RAG dataset, all-or-nothing quota |
| `POST` | `/api/kb/ingest` | 1/file | Multipart `files` |
| `GET` | `/api/kb/documents` · `/api/kb/documents/{id}/chunks` | — | List documents · list a document's chunks |
| `DELETE` | `/api/kb/documents/{id}` | — | Delete a document and its chunks |
| `POST` | `/api/kb/search` | — | `{query, top_k, mode, doc_ids?, file_types?}` |
| `POST` | `/api/kb/ask` | 1 | Cited RAG answer + the context it used |
| `GET` · `POST` | `/api/agents` · `/api/agents/{id}/run` | 1 | Agent catalog · run an agent `{input, use_kb?}` |
| `GET` | `/api/history` · `/api/activity` | — | Event-log views |

Example: grade an answer from your own RAG pipeline (this is the `mtls-config` golden case):

```bash
curl -X POST http://127.0.0.1:8000/api/evaluate/rag \
  -H "Content-Type: application/json" \
  -H "X-Internal-Api-Key: $INTERNAL_API_SECRET" \
  -d '{
    "query": "How do I enable mutual TLS between services in the mesh?",
    "context": ["To require mTLS for every workload in a namespace, apply a PeerAuthentication resource in that namespace with spec.mtls.mode set to STRICT. The resource must be named default to apply namespace-wide."],
    "actual_output": "Apply a PeerAuthentication resource named default in the namespace with spec.mtls.mode: STRICT."
  }'
```

---

## 📁 Project structure

```
qa-knowledge-platform/
├── backend/                  FastAPI app (run from this folder)
│   ├── main.py               routes, auth (X-Internal-Api-Key), rate-limit wiring, field caps
│   ├── config.py             every env setting + the provider chain
│   ├── llm.py                OpenAI-compatible chat, fallback chain, provider cooldowns
│   ├── metrics.py            DeepEval: G-Eval, AnswerRelevancy, Faithfulness via the chain
│   ├── rate_limit.py         per-client hourly + global daily limits, atomic batches
│   ├── rag.py · agents.py    Ask AI (cited RAG) and the QA agent catalog
│   ├── events.py             JSONL activity log (dashboard, history, audit)
│   ├── kb/                   parsers, recursive chunker, embedders, hybrid store
│   ├── data/                 server copies of the golden datasets
│   └── tests/                unit tests + live integration tests
├── frontend/                 Next.js 16 app; app/api/[...path] is the server-side proxy
├── data/                     golden datasets used by tests/ (kept identical to backend/data)
├── tests/                    DeepEval suites: G-Eval (manual QA) and RAG gate (automation)
├── samples/                  demo documents to ingest
├── docs/screenshots/         README images
├── .github/workflows/        deepeval-ci · backend-integration · frontend-ci
├── render.yaml               Render blueprint for the backend
├── ARCHITECTURE.md · DEPLOY.md · overview.html
└── requirements.txt          backend deps + pytest
```

---

## 🔌 Wiring in your own chatbot or RAG system

The suites use fixture `actual_output`s, so they run with zero external dependencies. To gate a live system:

- **Chatbot:** in `tests/test_insurance_chatbot.py`, replace `case["actual_output"]` with a call to your bot. Keep `expected_output` and `retrieval_context` as ground truth.
- **RAG pipeline:** in `tests/test_rag_technical_docs.py`, implement `get_rag_response()` with a `requests.post(...)` to your endpoint.
- **Over HTTP:** `POST /api/evaluate/rag` with `{query, context[], actual_output}`, as in the curl example above. The Automation page generates one for any case.

---

## 🤝 Contributing

1. Fork the repo and create a branch: `git checkout -b feature/my-change`.
2. Run `pytest backend/tests/test_unit.py` and, for frontend changes, `npm run lint && npm run build` in `frontend/`.
3. Open a pull request. CI runs the DeepEval gate, the backend integration tests and the frontend build.

> [!WARNING]
> Several golden cases are **meant to fail**: they are planted regressions. Don't "fix" those cases or loosen thresholds to turn a suite green. If you change a dataset, edit both `data/` and `backend/data/`, because a unit test checks they are identical.

---

<div align="center">

Built with [DeepEval](https://github.com/confident-ai/deepeval) · [FastAPI](https://fastapi.tiangolo.com) · [Next.js](https://nextjs.org) · [Groq](https://groq.com) · [Google Gemini](https://ai.google.dev) · [NVIDIA NIM](https://build.nvidia.com)

</div>
