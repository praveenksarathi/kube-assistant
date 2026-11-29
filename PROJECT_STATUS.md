# Project Status — Kube Assistant

**Last updated:** 2025-11  
**Status:** Active development — paused at end of Milestone 3 (partial)  
**Repository:** https://github.com/praveenksarathi/kube-assistant  
**Branch:** `main`

---

## Quick Start (resume development)

```bash
# 1. Open WSL terminal
wsl -d Ubuntu-24.04

# 2. Start Qdrant
cd ~/projects/kube-assistant
docker compose up qdrant -d

# 3. Ensure Ollama is running on Windows (starts automatically, verify with:)
curl -s http://172.30.48.1:11434/api/tags

# 4. Start backend
cd ~/projects/kube-assistant/backend
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# 5. Start frontend (second WSL terminal)
cd ~/projects/kube-assistant/frontend
npm run dev

# 6. Open browser
# http://localhost:3000
```

---

## Overall Architecture

```
Windows 11 Host
├── Ollama (native Windows service, GPU-accelerated)
│   ├── qwen3:4b          — conversational LLM (~2.5 GB VRAM)
│   └── nomic-embed-text  — embeddings (~300 MB VRAM)
│
└── WSL2 / Ubuntu 24.04
    ├── FastAPI backend     → http://127.0.0.1:8000
    ├── React frontend      → http://127.0.0.1:3000
    └── Docker (via Docker Desktop)
        └── Qdrant v1.9.0   → http://127.0.0.1:6333
```

**Key networking fact:** Ollama is at `http://172.30.48.1:11434` from WSL (Windows host IP on the WSL bridge). This is set in `~/projects/kube-assistant/.env` as `OLLAMA_BASE_URL`. The `.env` file is **not** committed to git (it contains the local IP).

---

## Milestone Progress

| Milestone | Status | Notes |
|---|---|---|
| **M1: Foundation** | ✅ Complete | Server runs, DB migrated, diagnostics working |
| **M2: Ollama Integration** | ✅ Complete | Streaming chat working end-to-end |
| **M3: RAG Pipeline** | 🔶 Partial | Ingestion components written, not yet wired together |
| **M4: Agent Workflow** | ❌ Not started | LangGraph DAG |
| **M5: Kubernetes Integration** | ❌ Not started | Python client, kind cluster |
| **M6: Manifest Generation** | ❌ Not started | kubeconform, YAML generation |
| **M7: Controlled Deployment** | ❌ Not started | Approval workflow |
| **M8: Troubleshooting** | ❌ Not started | Pod diagnosis |
| **M9: Polish** | ❌ Not started | Scripts, docs |

---

## Implemented Features (Working)

### Backend

| Feature | File | Status |
|---|---|---|
| FastAPI application factory with lifespan | `app/main.py` | ✅ |
| Pydantic settings loaded from `.env` | `app/core/config.py` | ✅ |
| `.env` file discovered by walking up directory tree | `app/core/config.py` | ✅ |
| Structlog structured logging (console + JSON) | `app/core/logging.py` | ✅ |
| Request ID middleware | `app/main.py` | ✅ |
| CORS restricted to localhost:3000 | `app/main.py` | ✅ |
| Application exception hierarchy | `app/core/exceptions.py` | ✅ |
| SQLite async engine (aiosqlite + SQLAlchemy) | `app/database/engine.py` | ✅ |
| All 6 ORM models | `app/database/models.py` | ✅ |
| Alembic migration (initial schema) | `app/database/migrations/` | ✅ |
| `GET /api/health` liveness endpoint | `app/api/routes/health.py` | ✅ |
| `GET /api/v1/system/diagnostics` | `app/api/routes/system.py` | ✅ |
| GPU detection via nvidia-smi | `app/services/diagnostics.py` | ✅ |
| Qdrant health check (v1.9 endpoint `/healthz`) | `app/services/diagnostics.py` | ✅ |
| Ollama HTTP client with endpoint discovery | `app/llm/client.py` | ✅ |
| WSL2 gateway IP discovery | `app/llm/client.py` | ✅ |
| Inference semaphore (1 concurrent LLM call) | `app/llm/client.py` | ✅ |
| Embedding client with LRU cache | `app/llm/embeddings.py` | ✅ |
| Model status and VRAM diagnostics | `app/llm/diagnostics.py` | ✅ |
| Security-hardened system prompt | `app/llm/prompts.py` | ✅ |
| `POST /api/v1/chat` with SSE streaming | `app/api/routes/chat.py` | ✅ |
| Conversation persistence (create/load/list/delete) | `app/services/conversation.py` | ✅ |
| `GET/DELETE /api/v1/conversations` | `app/api/routes/chat.py` | ✅ |
| `GET /api/v1/models` and `/models/status` | `app/api/routes/models.py` | ✅ |
| Qdrant collection management | `app/rag/qdrant_client.py` | ✅ |
| Document loaders (md, pdf, html, yaml, dockerfile) | `app/rag/ingestion/loaders.py` | ✅ |
| Type-aware text splitters | `app/rag/ingestion/splitters.py` | ✅ |
| Credential/secret sanitiser | `app/rag/ingestion/sanitiser.py` | ✅ |
| Chunk metadata builder | `app/rag/ingestion/metadata.py` | ✅ |

### Frontend

| Feature | File | Status |
|---|---|---|
| React 18 + Vite + TypeScript | `src/main.tsx`, `App.tsx` | ✅ |
| Tailwind CSS dark theme | `src/index.css` | ✅ |
| Chat panel with SSE streaming | `src/components/chat/ChatPanel.tsx` | ✅ |
| Message bubbles (user + assistant) | `src/components/chat/MessageBubble.tsx` | ✅ |
| Markdown rendering with syntax highlighting | `src/components/chat/MessageBubble.tsx` | ✅ |
| Copy-to-clipboard for code blocks | `src/components/chat/MessageBubble.tsx` | ✅ |
| Auto-resizing chat input | `src/components/chat/ChatInput.tsx` | ✅ |
| Streaming cursor animation | `src/index.css` | ✅ |
| Auto-scroll to latest message | `src/components/chat/ChatPanel.tsx` | ✅ |
| Conversation sidebar with history | `src/components/sidebar/Sidebar.tsx` | ✅ |
| New conversation button | `src/components/sidebar/Sidebar.tsx` | ✅ |
| Delete conversation | `src/components/sidebar/Sidebar.tsx` | ✅ |
| Backend connection indicator | `src/components/status/ConnectionIndicator.tsx` | ✅ |
| Model name + VRAM display | `src/components/status/ModelStatus.tsx` | ✅ |
| useChat hook managing all state | `src/hooks/useChat.ts` | ✅ |
| SSE event parsing | `src/services/chatService.ts` | ✅ |

---

## Incomplete Features (Milestone 3 — In Progress)

The RAG pipeline components are written but **not yet connected**. The following files exist but are not yet wired into the ingestion pipeline or retrieval flow:

| Component | File | What's missing |
|---|---|---|
| Qdrant collection init at startup | `app/rag/qdrant_client.py` | `ensure_collection_exists()` not called in `main.py` lifespan |
| BM25 sparse encoder | Not yet written | `app/rag/retrieval/keyword.py` — needs `fastembed` BM25 sparse vector generation |
| Semantic retriever | Not yet written | `app/rag/retrieval/semantic.py` |
| RRF fusion | Not yet written | `app/rag/retrieval/fusion.py` |
| Hybrid retriever orchestrator | Not yet written | `app/rag/retrieval/retriever.py` |
| Ingestion pipeline orchestrator | Not yet written | `app/rag/ingestion/pipeline.py` — wires loaders → sanitiser → splitters → embed → upsert |
| RAG document service | Not yet written | `app/rag/documents.py` — list/delete by document ID |
| RAG API endpoints | Not yet written | `app/api/routes/rag.py` — POST /ingest, GET /documents, DELETE /documents/{id} |
| RAG integration in chat | Not yet done | `app/api/routes/chat.py` — retrieval before LLM call |
| Citations in responses | Not yet done | `app/llm/prompts.py` — `format_retrieved_documents()` exists, not called |
| RAG schemas | Not yet written | `app/schemas/rag.py` |
| Documents page (frontend) | Not yet written | `frontend/src/pages/DocumentsPage.tsx` |
| SourceCitations component | Not yet written | `frontend/src/components/chat/SourceCitations.tsx` |

---

## Known Bugs and Technical Debt

### Bugs

| ID | Description | Location | Severity |
|---|---|---|---|
| BUG-001 | `get_settings()` is decorated with `@lru_cache` — if `.env` changes at runtime, settings are stale. Only matters during development. | `app/core/config.py` | Low |
| BUG-002 | The Alembic `env.py` manually reads `.env` by parsing key=value lines. It does not handle quoted values (`KEY="value with spaces"`). | `app/database/migrations/env.py` | Low |
| BUG-003 | `_read_wsl2_gateway()` in `client.py` skips IPs starting with `10.255` (Ultrahub VPN DNS). If the actual WSL gateway is in the 10.255 range on a different machine, Ollama discovery would fail. The `.env` explicit override works around this. | `app/llm/client.py` | Low |
| BUG-004 | The chat endpoint's `_stream_chat` function takes a `db: AsyncSession` parameter but the actual DB session used is created inside `stream_with_own_session()`. The parameter is unused and misleading. | `app/api/routes/chat.py` | Low (cosmetic) |

### Technical Debt

| Item | Description | Priority |
|---|---|---|
| TD-001 | No unit tests written yet. The spec requires 90% coverage on agent nodes and 95% on security modules. | High |
| TD-002 | `fastembed` is in `pyproject.toml` but not installed in WSL `.venv` — it will be needed for BM25 sparse vectors in Milestone 3. | High |
| TD-003 | `langgraph`, `langchain-core`, `pymupdf`, `beautifulsoup4` are in `pyproject.toml` but not yet installed in WSL `.venv`. Need `pip install` before Milestone 4 work. | Medium |
| TD-004 | The `services/__init__.py` and `agents/__init__.py` and several other `__init__.py` files are missing. Python imports work via implicit namespace packages in 3.3+ but explicit `__init__.py` is cleaner. | Low |
| TD-005 | SQLAlchemy `echo=True` in development (logs all SQL). Should be `echo=False` by default and only enabled with `LOG_LEVEL=DEBUG`. | Low |
| TD-006 | No `pytest` test infrastructure exists yet — no `conftest.py`, no test fixtures, no CI configuration. | High |
| TD-007 | `workspace_id` is accepted by chat API but not yet used — context resolution (Milestone 4) needs it. | Low |

### Known Limitations

| Item | Description |
|---|---|
| LIM-001 | Chat currently goes straight to the LLM with no intent classification, RAG, or agent workflow. The full LangGraph pipeline (Milestone 4) is not yet built. |
| LIM-002 | The model `qwen3:4b` does not support the `/api/ps` VRAM reporting reliably — `loaded_model` in `/api/v1/models/status` may show `null` even when the model is in memory. |
| LIM-003 | No Kubernetes integration yet — the cluster dashboard does not exist. |
| LIM-004 | The `.env` file is machine-specific (contains `172.30.48.1` Ollama IP) and must be recreated on each new machine. |

---

## Exact Next Steps to Resume

Resume from **Task 3.2 (ingestion pipeline orchestrator)**. The individual components (loaders, splitters, sanitiser, metadata) are written and tested manually. What remains is:

### Step 1 — Install missing Python dependencies (WSL)

```bash
cd ~/projects/kube-assistant/backend
source .venv/bin/activate
pip install fastembed pymupdf beautifulsoup4 lxml qdrant-client langgraph langchain-core tenacity aiofiles
```

Verify:
```bash
python -c "from fastembed import SparseTextEmbedding; print('fastembed OK')"
python -c "import fitz; print('pymupdf OK')"
python -c "from qdrant_client import AsyncQdrantClient; print('qdrant-client OK')"
```

### Step 2 — Complete `app/rag/ingestion/pipeline.py`

Write the ingestion orchestrator that:
1. Accepts a file path or directory path
2. Calls `should_skip_file()` → `load_document()` → `sanitise_text()` → `split_document()`
3. For each chunk: calls `build_chunk_payload()` → `embed_text()` → creates `PointStruct` → calls `upsert_points()`
4. Creates/updates the `RagDocument` record in SQLite
5. Returns `IngestionResult` (counts: files, chunks created, chunks skipped, errors)

Reference: `tasks.md` Task 3.2 for full implementation notes.

### Step 3 — Write `app/rag/retrieval/` modules

Three files needed:
- `semantic.py` — embed query, call `search_dense()`
- `keyword.py` — use `fastembed.SparseTextEmbedding` for BM25, call `search_sparse()`
- `fusion.py` — Reciprocal Rank Fusion (RRF k=60)
- `retriever.py` — orchestrates semantic + keyword in parallel, applies RRF, returns `List[RetrievedDocument]`

Reference: `tasks.md` Task 3.3.

### Step 4 — Write `app/api/routes/rag.py` and `app/schemas/rag.py`

Endpoints:
- `POST /api/v1/rag/ingest`
- `GET /api/v1/rag/documents`
- `DELETE /api/v1/rag/documents/{id}`
- `POST /api/v1/rag/query` (debug)

Reference: `tasks.md` Task 3.4.

### Step 5 — Wire RAG into chat

In `app/api/routes/chat.py`, before the LLM call in `_stream_chat`:
1. Call `retriever.retrieve(query=message, top_k=8, cluster_version=None)`
2. Call `format_retrieved_documents(docs)` from `prompts.py`
3. Pass the formatted context into `build_chat_messages()`
4. Include citation metadata in the `done` SSE event

Reference: `tasks.md` Task 3.5.

### Step 6 — Add Qdrant init to startup

In `app/main.py` lifespan, after DB init:
```python
from app.rag.qdrant_client import ensure_collection_exists
await ensure_collection_exists()
```

### Step 7 — Ingest Kubernetes documentation

After the pipeline is working:
```bash
# From WSL, with backend running
curl -X POST http://127.0.0.1:8000/api/v1/rag/ingest \
  -H "Content-Type: application/json" \
  -d '{"source_path": "/home/praveen/projects/kube-assistant/knowledge/kubernetes", "recursive": true}'
```

Alternatively run `scripts/ingest-knowledge.ps1` once it is written (Task 3.6).

### Step 8 — After M3 is complete, begin M4 (LangGraph Agent Workflow)

Install LangGraph:
```bash
pip install langgraph langchain-core
```

Then implement per `tasks.md` Tasks 4.1–4.6.

---

## Environment Details

### WSL Environment

| Item | Value |
|---|---|
| Distribution | Ubuntu 24.04 |
| User | `praveen` |
| Project path | `/home/praveen/projects/kube-assistant` |
| Python | 3.12.3 |
| Venv | `/home/praveen/projects/kube-assistant/backend/.venv` |
| Node | 20.x |

### Windows Environment

| Item | Value |
|---|---|
| Ollama version | 0.40.19 |
| Ollama host | `0.0.0.0:11434` (set via `OLLAMA_HOST` env var) |
| Ollama IP from WSL | `172.30.48.1:11434` |
| GPU | NVIDIA RTX 3070 Laptop, 8192 MB VRAM |
| Available VRAM at runtime | ~6200 MB |

### Key `.env` Values (not committed — recreate manually)

```bash
OLLAMA_BASE_URL=http://172.30.48.1:11434
LLM_MODEL=qwen3:4b
EMBED_MODEL=nomic-embed-text
DATABASE_URL=sqlite+aiosqlite:////home/praveen/projects/kube-assistant/data/sqlite/kube_assistant.db
QDRANT_URL=http://localhost:6333
KUBERNETES_CONTEXT=kind-kube-assistant
PERMITTED_NAMESPACES=dev,staging
LOG_FORMAT=console
LOG_LEVEL=INFO
```

The `OLLAMA_BASE_URL` IP (`172.30.48.1`) may change if WSL networking is reset. If Ollama stops being reachable, run:
```bash
ip route | grep default | awk '{print $3}'
```
and update `.env` with the new IP.

### External Services Required

| Service | How to start | Required for |
|---|---|---|
| Ollama (Windows) | Auto-starts; verify with `ollama list` in PowerShell | LLM inference, embeddings |
| Qdrant | `docker compose up qdrant -d` from project root in WSL | Vector search (M3+) |
| kind cluster | `scripts/setup-kind.ps1` (not yet written) | Kubernetes ops (M5+) |

### Python Dependencies Installed in `.venv`

Confirmed installed (as of last session):
- `fastapi`, `uvicorn[standard]`, `pydantic`, `pydantic-settings`
- `sqlalchemy[asyncio]`, `aiosqlite`, `alembic`
- `httpx`, `pyyaml`, `structlog`, `python-multipart`
- `kubernetes`, `tenacity`, `aiofiles`

**Not yet installed** (needed for M3+):
- `fastembed` — BM25 sparse vectors
- `pymupdf` — PDF extraction
- `beautifulsoup4`, `lxml` — HTML extraction
- `qdrant-client` — Qdrant Python client (verify: `python -c "from qdrant_client import AsyncQdrantClient"`)
- `langgraph`, `langchain-core` — agent workflow (M4)

---

## Commands Reference

### Backend

```bash
# Start server (development)
cd ~/projects/kube-assistant/backend
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Run database migrations
cd ~/projects/kube-assistant/backend
source .venv/bin/activate
python -m alembic upgrade head

# Install all dependencies
pip install -e ".[dev]"

# Check which packages are installed
pip list | grep -E "fastapi|sqlalchemy|qdrant|langgraph|fastembed"
```

### Frontend

```bash
# Start dev server
cd ~/projects/kube-assistant/frontend
npm run dev

# Install dependencies
npm install

# Type check
npm run type-check

# Build for production
npm run build
```

### Infrastructure

```bash
# Start Qdrant only
docker compose up qdrant -d

# Start full stack (requires Dockerfiles to be complete)
docker compose up -d

# Stop all
docker compose down

# Check Qdrant health
curl -s http://localhost:6333/healthz

# Check Ollama from WSL
curl -s http://172.30.48.1:11434/api/tags | python3 -m json.tool

# Check all diagnostics
curl -s http://127.0.0.1:8000/api/v1/system/diagnostics | python3 -m json.tool
```

### Git

```bash
# Sync from Windows (run in WSL after making changes on Windows via Kiro)
cd ~/projects/kube-assistant
git pull origin main

# Check what's changed
git log --oneline -10
git status
```

---

## API Endpoints (Implemented)

| Method | Path | Status | Description |
|---|---|---|---|
| GET | `/api/health` | ✅ | Liveness check |
| GET | `/api/v1/system/diagnostics` | ✅ | Full system health with GPU info |
| GET | `/api/v1/models` | ✅ | List Ollama models |
| GET | `/api/v1/models/status` | ✅ | Active model and VRAM status |
| POST | `/api/v1/chat` | ✅ | Streaming chat via SSE |
| GET | `/api/v1/conversations` | ✅ | List conversations |
| GET | `/api/v1/conversations/{id}` | ✅ | Get conversation with messages |
| DELETE | `/api/v1/conversations/{id}` | ✅ | Delete conversation |
| POST | `/api/v1/rag/ingest` | ❌ | Not yet implemented |
| GET | `/api/v1/rag/documents` | ❌ | Not yet implemented |
| DELETE | `/api/v1/rag/documents/{id}` | ❌ | Not yet implemented |
| GET | `/api/v1/kubernetes/health` | ❌ | Not yet implemented |
| POST | `/api/v1/manifests/validate` | ❌ | Not yet implemented |
| POST | `/api/v1/deployments/approve` | ❌ | Not yet implemented |

Full OpenAPI docs available at `http://127.0.0.1:8000/docs` while server is running.

---

## Repository Structure (Current)

```
kube-assistant/
├── .env.example              ← copy to .env and set OLLAMA_BASE_URL
├── .gitattributes
├── .gitignore
├── docker-compose.yml
├── PROJECT_STATUS.md         ← this file
│
├── backend/
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── Dockerfile
│   └── app/
│       ├── main.py
│       ├── api/
│       │   ├── dependencies.py
│       │   └── routes/
│       │       ├── health.py      ✅
│       │       ├── system.py      ✅
│       │       ├── chat.py        ✅
│       │       ├── models.py      ✅
│       │       └── rag.py         ❌ (not yet written)
│       ├── core/
│       │   ├── config.py          ✅
│       │   ├── exceptions.py      ✅
│       │   └── logging.py         ✅
│       ├── database/
│       │   ├── engine.py          ✅
│       │   ├── models.py          ✅
│       │   └── migrations/        ✅
│       ├── llm/
│       │   ├── client.py          ✅
│       │   ├── embeddings.py      ✅
│       │   ├── diagnostics.py     ✅
│       │   └── prompts.py         ✅
│       ├── rag/
│       │   ├── qdrant_client.py   ✅ (written, not yet wired to startup)
│       │   ├── documents.py       ❌
│       │   ├── ingestion/
│       │   │   ├── loaders.py     ✅
│       │   │   ├── splitters.py   ✅
│       │   │   ├── sanitiser.py   ✅
│       │   │   ├── metadata.py    ✅
│       │   │   └── pipeline.py    ❌ (not yet written — next task)
│       │   └── retrieval/
│       │       ├── semantic.py    ❌
│       │       ├── keyword.py     ❌
│       │       ├── fusion.py      ❌
│       │       └── retriever.py   ❌
│       ├── schemas/
│       │   ├── chat.py            ✅
│       │   ├── models.py          ✅
│       │   ├── system.py          ✅
│       │   └── rag.py             ❌
│       └── services/
│           ├── conversation.py    ✅
│           └── diagnostics.py     ✅
│
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.ts
│   ├── postcss.config.js
│   └── src/
│       ├── App.tsx                ✅
│       ├── main.tsx               ✅
│       ├── index.css              ✅
│       ├── types/chat.ts          ✅
│       ├── services/
│       │   ├── api.ts             ✅
│       │   └── chatService.ts     ✅
│       ├── hooks/useChat.ts       ✅
│       └── components/
│           ├── chat/
│           │   ├── ChatPanel.tsx      ✅
│           │   ├── MessageBubble.tsx  ✅
│           │   ├── ChatInput.tsx      ✅
│           │   └── SourceCitations.tsx ❌
│           ├── sidebar/Sidebar.tsx    ✅
│           └── status/
│               ├── ConnectionIndicator.tsx ✅
│               └── ModelStatus.tsx         ✅
│
├── data/                     ← gitignored, created locally
│   ├── sqlite/               ← kube_assistant.db lives here
│   ├── qdrant/               ← Qdrant storage
│   └── schemas/              ← kubeconform schemas (M6)
│
├── knowledge/                ← documentation for RAG ingestion (empty)
│   ├── kubernetes/
│   ├── helm/
│   ├── kustomize/
│   └── runbooks/
│
└── workspaces/               ← user application directories (gitignored)
```

---

## Spec Documents

The full specification is in `.kiro/specs/kube-assistant/`:

| File | Description |
|---|---|
| `requirements.md` | 47 functional + non-functional requirements, user stories, acceptance criteria |
| `design.md` | Architecture, LangGraph graph, DB schema, API spec, security model, Mermaid diagrams |
| `tasks.md` | 47 implementation tasks across 9 milestones with files, dependencies, acceptance criteria |

Tasks 1.1–2.6 are **complete**. Tasks 3.1–3.2 are **partially complete** (components written, pipeline not wired). Resume at Task 3.2 (pipeline orchestrator).
