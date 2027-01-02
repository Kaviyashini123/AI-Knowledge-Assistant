# Nexus AI — Agentic RAG Knowledge Assistant

[![Nexus AI CI](https://github.com/Kaviyashini123/AI-Knowledge-Assistant/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Kaviyashini123/AI-Knowledge-Assistant/actions/workflows/ci.yml)

A full-stack AI knowledge workspace that combines document-grounded question answering, automatic intent routing, adaptive retrieval, persistent conversation memory, and real-time response streaming.

Instead of sending every question to an LLM in the same way, Nexus AI selects the appropriate workflow, checks retrieved evidence, and attempts a focused recovery when the available document context is incomplete. It also makes the agent's decisions visible through an inspection workspace.

**Portfolio project · Working local application · Public deployment not yet configured**

[Architecture](docs/architecture.md) · [API reference](docs/api.md) · [Testing and evaluation](docs/evaluation.md)

## Application preview

![Nexus AI welcome screen in dark mode, with Agentic RAG and memory enabled.](docs/screenshots/01-welcome.webp)

**Document-grounded Q&A** — answers include inline citations and retrieved source documents.

![Document Q&A response about deep learning with retrieved sources.](docs/screenshots/07-document-qa.webp)

**Adaptive recovery diagnostics** — inspect query rewriting, additional searches, final evidence status and actual execution metadata.

![Agent Insights showing an adaptive recovery and execution overview.](docs/screenshots/10-adaptive-recovery.webp)

[Explore the full screenshot gallery →](docs/screenshots/README.md)

## Project highlights

| 258 automated tests | 95% backend statement coverage | 100% Hit Rate@3 |
| :--- | :--- | :--- |
| All passed in the final Windows test run | 1,527 of 1,606 measured statements | 12-question local retrieval evaluation |
| Unit, HTTP integration and cancellation tests | Includes API routes and core services | 91.67% Top-1 accuracy; 0.9583 MRR |

> Results are measured on the development environment and a small local evaluation corpus. Retrieval scores measure whether expected documents were found, not the factual accuracy of every generated answer. See [evaluation details](docs/evaluation.md) for methodology and limitations.

## Features

- **Three chat modes:** Agentic RAG (automatic), General Chat, and Document Q&A.
- **Knowledge base:** upload, ingest, list and delete PDF, DOCX and TXT documents (up to 10 MB per file).
- **Semantic retrieval:** Gemini embeddings, persistent ChromaDB, cosine-distance filtering and chunk-level source references.
- **Adaptive RAG:** evidence evaluation, query rewriting or decomposition, batched recovery searches and deduplicated evidence.
- **Evidence-aware responses:** grounded-answer instructions, partial answers when evidence is incomplete, and an explicitly labeled general-knowledge fallback for ordinary questions when document evidence is insufficient.
- **Conversation memory:** resolve follow-up references, restore persistent history and delete saved chats. Memory is available in automatic mode.
- **Real-time streaming:** server-sent events (SSE), progressive Markdown, live processing status, Stop and Restore question controls.
- **Agent Insights:** view selected intent, tool, routing reason, evidence status, recovery strategy and execution time for agent responses.
- **Resilience and efficiency:** shared Gemini client, bounded query-embedding cache, batch embedding requests, retry configuration, sanitized provider error responses and cancellation-aware persistence.
- **Responsive workspace:** purple-accent UI, light/dark themes, recent conversations, document management and settings.

## Architecture

![Nexus AI local architecture: React workspace accesses FastAPI via Vite, which coordinates document ingestion, retrieval, Gemini generation and SQLite conversation memory.](docs/diagrams/architecture.png)

The backend is implemented with custom Python agent orchestration, not an external agent framework. The frontend accesses the API through a Vite development proxy. Stored documents and conversation records remain in local persistence; Gemini is an external service for embeddings and generation.

### How it works

1. **Ingest:** extract document text, split it into chunks, generate 768-dimensional embeddings and index them with document/chunk metadata.
2. **Route:** classify the question into a suitable tool or knowledge-query flow. Resolve conversational references first when memory is enabled.
3. **Retrieve and evaluate:** search relevant chunks, filter by distance, and assess evidence sufficiency in automatic mode.
4. **Recover:** when eligible, rewrite the query or decompose missing information into focused subqueries. Merge and reassess if new evidence is retrieved.
5. **Respond:** stream text and processing events, attach retrieved sources and diagnostics, and persist completed turns when memory is enabled.

See the [system design and adaptive retrieval diagrams](docs/architecture.md) for detailed routing and recovery logic.

## Technology stack

| Layer | Technologies |
| --- | --- |
| Backend | Python 3.12, FastAPI, Uvicorn, Pydantic |
| AI | Google Gemini SDK (`google-genai`), Gemini generation and embeddings |
| Retrieval | Custom RAG pipeline, ChromaDB |
| Persistence | SQLite (conversation history), ChromaDB (document vectors), local uploads |
| Document processing | `pypdf`, `python-docx`, plain-text processing |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, Framer Motion, Lucide, React Markdown, Axios |
| Streaming | HTTP Server-Sent Events, Fetch/AbortController |
| Quality assurance | pytest, pytest-cov, HTTPX, isolated SQLite, frontend TypeScript and Oxlint |

## Getting started

### Prerequisites

- Python 3.12 (tested with 3.12.10).
- Node.js and npm compatible with the project's Vite version.
- Git.
- A valid Gemini API key with access to the configured generation and embedding models.
- An internet connection for Gemini requests.

The documented commands use Windows PowerShell and are run from the project root unless noted.

### 1. Clone and install backend dependencies

```powershell
git clone https://github.com/Kaviyashini123/AI-Knowledge-Assistant.git
cd AI-Knowledge-Assistant

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
```

If the Python launcher is unavailable, use a verified Python 3.12 executable to create the virtual environment instead. The Python dependencies are not yet version-pinned.

### 2. Configure Gemini

Copy the example environment file only if you do not already have a local configuration:

```powershell
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
notepad .env
```

Set the following variable in the new local file:

```dotenv
GEMINI_API_KEY=your_api_key_here
```

Never commit a real key or expose it in frontend JavaScript. Configure it on the backend only. The development configuration used `gemini-3.5-flash-lite` for generation and `gemini-embedding-001` for embeddings, with 768 output dimensions; check `backend/app/core/config.py` for the current model IDs. Changing embedding models or dimensions may require rebuilding the vector index.

### 3. Start FastAPI (terminal 1)

```powershell
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

- API: http://127.0.0.1:8000
- Interactive OpenAPI documentation: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

### 4. Start the frontend (terminal 2)

From the project root in a separate PowerShell window:

```powershell
cd frontend
npm install
npm run dev
```

If a committed, matching `package-lock.json` exists, use `npm ci` in place of `npm install` for a lockfile-based installation.

Open **http://localhost:5173**. The development server proxies `/api`, `/conversations` and `/health` to the local backend. Keep both terminals running.

### 5. Try the workspace

1. Open **Knowledge Base** and upload a document with extractable text.
2. In **Settings**, select **Agentic RAG** and enable memory.
3. Ask: "According to my uploaded document, what are its main ideas?"
4. Ask a follow-up such as: "Can you give me an example of that?"
5. Inspect the retrieved sources and open **View Insights** on an agent response.
6. Switch to **Document Q&A** to query only the uploaded content or **General Chat** for a stateless general response.
7. Try **Stop** during a long response; use **Restore question** to recover the original text without automatically resending.

The knowledge base starts empty on a fresh installation. Use your own non-sensitive documents or the repository's evaluation fixtures.

## API overview

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/` | Service welcome |
| GET | `/health` | Backend health response |
| POST | `/api/chat` | Complete JSON chat answer |
| POST | `/api/chat/stream` | Streaming SSE chat response |
| POST | `/api/documents/upload` | Upload and index a document |
| GET | `/api/documents/` | List documents and chunk counts |
| DELETE | `/api/documents/{document_id}` | Delete document, stored chunks and original file |
| POST | `/conversations` | Create a conversation |
| GET | `/conversations` | List saved conversations |
| GET | `/conversations/{conversation_id}` | Get conversation metadata |
| GET | `/conversations/{conversation_id}/messages` | Get recent saved messages |
| DELETE | `/conversations/{conversation_id}` | Delete a conversation and its messages |

Example request (while the backend is running):

```powershell
$body = @{
    message = "What is machine learning?"
    mode = "auto"
    enable_memory = $false
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/chat" `
    -Method Post -ContentType "application/json" -Body $body
```

See the [API reference](docs/api.md) for request bodies, event schemas, memory restrictions and failure handling.

## Testing and performance

Run the automated backend suite:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -v
python -m pytest --cov=backend.app --cov-report=term-missing --cov-report=html
```

The HTTP integration tests mock external AI/vector services and use temporary SQLite and upload storage. Live retrieval evaluations are separate and use real Gemini embeddings and the populated knowledge base.

```powershell
python -m tests.evaluation.evaluate_retrieval
```

Run this evaluation only with the expected evaluation documents indexed; results can change when the corpus or model configuration changes.

### Recorded benchmarks

| Measurement | Recorded result |
| --- | ---: |
| Complete backend suite | 258 passed |
| API integration tests | 31 passed |
| Cancellation tests | 10 passed |
| Standard retrieval, 12 questions | Hit Rate@3: 100% |
| Top-1 retrieval accuracy | 91.67% |
| Mean reciprocal rank | 0.9583 |
| Three query embeddings: sequential vs. batch | 1.4729 s vs. 0.4315 s (3.41× observed speedup) |
| Cached single-query embedding | 0.000007 s vs. 0.508917 s on first request |
| Example browser-to-backend automatic SSE answer | 3.42 s total; 8 text chunks |
| Frontend production build | Successful; 2.08 s |
| Frontend lint | 0 errors, 5 warnings |

These timings are individual observed runs, not latency guarantees or statistically representative averages. A larger JS bundle warning was also reported during the production build. See [evaluation](docs/evaluation.md).

### Frontend verification

```powershell
cd frontend
npm run lint
npm run build
```

The production build is generated in `frontend/dist/`. Serving it as a deployed full-stack application still requires configuring API routing and persistent storage.

## Project structure

```text
AI-Knowledge-Assistant/
├── backend/
│   └── app/
│       ├── agents/          # Routing, evidence evaluation, recovery, memory agent
│       ├── api/             # Chat, streaming, document and conversation endpoints
│       ├── core/            # Configuration
│       ├── memory/          # Context resolution and SQLite storage
│       ├── models/          # Pydantic request and response contracts
│       ├── rag/             # Retrieval and grounded answer preparation
│       ├── services/        # Gemini, embeddings, document processing, vector store
│       ├── streaming/       # SSE protocol and cancellation coordination
│       └── main.py          # FastAPI application
├── frontend/
│   └── src/
│       ├── components/      # Chat, workspace layout and diagnostics
│       ├── context/         # Theme and settings
│       ├── pages/           # Chat, documents, insights and settings
│       ├── services/        # HTTP and streaming API clients
│       └── types/           # TypeScript data contracts
├── tests/                   # Automated tests and retrieval evaluation
├── docs/                    # Architecture, API reference and evaluation
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
├── requirements-dev.txt
└── README.md
```

Local runtime directories such as `uploads/`, `chroma_db/` and `data/` are intentionally not part of the source repository.

## Scope, limitations and next steps

- Nexus AI is currently a **local, single-workspace portfolio application**, not a hosted multi-tenant service. Authentication, per-user access isolation, public deployment and operational monitoring are not implemented.
- Document extraction supports text-bearing PDF/DOCX/TXT files; scanned PDF OCR is not included.
- Retrieved passages and generated answers may be incomplete or incorrect. The evidence evaluator and grounding prompts reduce unsupported responses but are not a proof of factual accuracy or a complete defense against prompt injection.
- The SQLite history persists message text. Retrieved-source lists and agent diagnostics are available on current responses but are not stored with historical message records.
- Gemini receives relevant application inputs as part of embedding and generation; local storage does not mean offline inference. Avoid uploading secrets, personal data or confidential documents without an appropriate data-handling plan.
- Stopping a response prevents continued frontend updates and discards incomplete turns before commit; it cannot guarantee that an already-running provider call stops or that an already-committed completed turn is undone.
- Public deployment would require appropriate authentication, storage persistence, API quotas/rate limiting, HTTPS, API and SSE proxy configuration, and dependency/security review.

## Author

**Kaviyashini Visvalingam** — Artificial Intelligence undergraduate at SLIIT.

Built as an AI Engineering portfolio project to explore retrieval-augmented generation, adaptive decision-making, LLM application engineering, real-time full-stack interfaces and automated testing.
