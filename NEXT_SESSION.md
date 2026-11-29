# Next Session Handover — Kube Assistant

**Last updated:** 2025-11  
**Git branch:** main  
**Latest commit:** b12abc1 — feat: Milestone 6 - manifest generation and validation  
**Repository:** https://github.com/praveenksarathi/kube-assistant  
**WSL path:** /home/praveen/projects/kube-assistant  
**Windows path:** H:\study\kiro study\agentic-kubernetes\kube-assistant

---

## 1. Project Overview

A fully local, AI-powered Kubernetes deployment assistant. Users talk to it in natural language. It answers Kubernetes questions using RAG over official documentation, generates and validates Kubernetes manifests, and deploys to a local kind cluster — with mandatory human approval before any mutation.

**Key constraint:** Everything runs locally. Ollama on Windows for GPU inference. No cloud AI services.

---

## 2. Current Architecture

```
Windows 11
├── Ollama (native, GPU)          → http://172.30.48.1:11434
│   ├── qwen3:4b                  (LLM, ~2.5 GB VRAM)
│   └── nomic-embed-text          (embeddings, ~300 MB VRAM)
│
└── WSL2 / Ubuntu 24.04
    ├── FastAPI backend           → http://127.0.0.1:8000
    ├── React frontend            → http://127.0.0.1:3000
    └── Docker
        ├── Qdrant v1.13.6        → http://127.0.0.1:6333
        └── kind cluster          → https://127.0.0.1:41033
            ├── kube-assistant-control-plane (v1.30.0)
            ├── kube-assistant-worker
            └── kube-assistant-worker2
```

**Data flow:**
1. User message → FastAPI → LangGraph graph
2. Graph: intent_classifier → (context_resolver) → (app_analyser) → rag_retriever → (manifest_generator → manifest_validator) → response_generator
3. Response streams back as SSE tokens with citations

---

## 3. Completed Milestones

### M1 — Foundation ✅
- FastAPI + uvicorn, Pydantic settings, structlog
- SQLite (aiosqlite + SQLAlchemy) with 6 tables, Alembic migrations
- `GET /api/health`, `GET /api/v1/system/diagnostics` (GPU, Qdrant, Ollama, k8s, disk)
- Docker Compose stack (Qdrant)
- React frontend skeleton with Tailwind dark theme

### M2 — Ollama Integration ✅
- OllamaClient with WSL2 gateway IP auto-discovery
- Inference semaphore (max 1 concurrent LLM call)
- Embedding client with LRU cache
- `POST /api/v1/chat` — SSE streaming with token events
- Conversation persistence (create/load/list/delete)
- `GET /api/v1/models`, `GET /api/v1/models/status`
- Full chat UI: streaming messages, Markdown, syntax highlighting, copy button, conversation sidebar

### M3 — RAG Pipeline ✅
- Document ingestion: Markdown, PDF, HTML, YAML, Dockerfile
- Credential/secret sanitiser (strips PEM keys, Bearer tokens, Secret data)
- Type-aware chunking with section metadata
- Qdrant collection: dense (768-dim nomic) + sparse (BM25 fastembed) vectors
- Hybrid retrieval with Reciprocal Rank Fusion (RRF k=60)
- `POST /api/v1/rag/ingest`, `GET /api/v1/rag/documents`, `DELETE /api/v1/rag/documents/{id}`
- RAG integrated into chat with citations in `done` SSE event
- **190 Kubernetes docs ingested** from kubernetes/website repo (v1.32)

### M4 — LangGraph Agent Workflow ✅
- WorkflowState TypedDict (full field set for M4–M7)
- intent_classifier: JSON-structured LLM + keyword fallback for 13 intents
- context_resolver: namespace validation against PERMITTED_NAMESPACES
- rag_retriever: intent-aware query expansion + hybrid retrieval
- response_generator: RAG-grounded streaming response
- LangGraph DAG with Python-controlled conditional routing
- Per-node status SSE events ("Searching knowledge base…", "Generating response…")
- Citations and intent in `done` SSE event

### M5 — Kubernetes Integration ✅
- KubernetesClientManager: lazy-loaded typed API clients (CoreV1, AppsV1, NetworkingV1)
- Read-only ops: namespaces, pods, logs, deployments, services, events, ingresses
- Namespace validated against PERMITTED_NAMESPACES on every call
- `GET /api/v1/kubernetes/health` — returns connected=true, version=v1.30.0
- `GET /api/v1/kubernetes/namespaces|pods|deployments|services|events|ingresses`
- `GET /api/v1/kubernetes/pods/{name}/logs`
- 503 when cluster unreachable, 403 when namespace not permitted
- kind cluster running: 3 nodes (control-plane + 2 workers), v1.30.0
- RBAC applied: ClusterRole (read), Role in dev namespace (write)
- scripts/setup-kind.sh — idempotent cluster setup

### M6 — Manifest Generation and Validation ✅ (committed, not yet tested)
- app_analyser node: rule-based detection of app type, port, health path, env var names
- manifest_generator node: LLM generates YAML with security defaults
- manifest_validator node: kubeconform + structural checks
- validator.py: deprecated API check, label/selector check, privileged container check, hardcoded secret check
- `POST /api/v1/manifests/validate` — validate arbitrary YAML
- `POST /api/v1/manifests/generate` — generate + validate manifests for an app
- Updated LangGraph graph with M6 nodes and retry routing
- kubeconform v0.6.6 installed in WSL at /usr/local/bin/kubeconform

**M6 STATUS: committed (b12abc1) but NOT yet tested.** The session ended before running the validation and generation tests. The next session must test these before proceeding to M7.

---

## 4. Current Development State

The session ended while testing M6. The last action was committing M6 code. The two tests that were queued but not run:

```bash
# Test 1 — manifest validation
curl -s -X POST http://127.0.0.1:8000/api/v1/manifests/validate \
  -H "Content-Type: application/json" \
  -d '{
    "yaml_content": "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: test-app\n  namespace: dev\nspec:\n  replicas: 1\n  selector:\n    matchLabels:\n      app: test-app\n  template:\n    metadata:\n      labels:\n        app: test-app\n    spec:\n      containers:\n      - name: test-app\n        image: nginx:1.25\n        ports:\n        - containerPort: 80"
  }' | python3 -m json.tool

# Test 2 — manifest generation
curl -s -X POST http://127.0.0.1:8000/api/v1/manifests/generate \
  -H "Content-Type: application/json" \
  -d '{
    "app_name": "my-python-api",
    "image": "my-python-api:1.0.0",
    "port": 8000,
    "namespace": "dev",
    "app_type": "python_fastapi",
    "health_path": "/health"
  }' | python3 -m json.tool
```

---

## 5. Outstanding Tasks (in priority order)

### Immediate (complete M6 testing first)
1. **Test M6 endpoints** — run the two curl commands above, fix any errors
2. **Test manifest generation via chat** — send "Deploy a Python FastAPI app" via the chat UI

### M7 — Controlled Deployment (next milestone)
3. Write `app/security/approval.py` — token generation (SHA-256 of manifest+cluster+namespace+operation), storage, validation, single-use consumption
4. Write `app/agents/nodes/approval_manager.py` — generates token, emits `approval_required` SSE event, suspends LangGraph workflow
5. Write `app/agents/nodes/kubernetes_executor.py` (write operations) — validates approval token before applying manifests via `kubernetes.utils.create_from_dict`
6. Write `app/agents/nodes/deployment_verifier.py` — polls rollout status, streams status SSE events
7. Add approval endpoints: `POST /api/v1/deployments/{id}/approve`
8. Add `GET /api/v1/deployments/history`
9. Write `app/database/models.py` Deployment table usage (already defined, needs service layer)
10. Update LangGraph graph to include approval_manager → kubernetes_executor → deployment_verifier
11. Build approval UI components: `ApprovalCard.tsx`, `ManifestDiff.tsx`, `ValidationSummary.tsx`

### M8 — Troubleshooting
12. Write `app/agents/nodes/troubleshooter.py`
13. Pod diagnosis: logs + events + RAG retrieval for error patterns

### M9 — Polish
14. PowerShell scripts: `start.ps1`, `stop.ps1`, `diagnostics.ps1`
15. Frontend pages: DocumentsPage, ClusterDashboard, DeploymentHistoryPage
16. Full documentation: README, architecture.md, setup.md, security.md

---

## 6. Known Issues and Bugs

| ID | Description | Location | Severity |
|---|---|---|---|
| BUG-001 | `get_settings()` uses `@lru_cache` — `.env` changes require server restart | config.py | Low |
| BUG-002 | M6 not tested — may have import errors or runtime issues | M6 nodes | High (test first) |
| BUG-003 | `validation_retry_count` is set to 0 in manifest_generator but never incremented before routing back — infinite retry possible | graph.py + manifest_generator.py | Medium |
| BUG-004 | `app_analyser` node only runs if `application_context` has `workspace_path` set, but nothing sets it from the chat message yet — users need to specify the path explicitly | app_analyser.py | Medium |
| BUG-005 | Frontend has no pages for Documents, Cluster Dashboard, or Deployment History — only Chat works | frontend | Low (M9) |

**BUG-003 fix:** In `manifest_validator_node`, increment `validation_retry_count` before returning:
```python
return {
    "validation_results": result_dict,
    "validation_retry_count": state.get("validation_retry_count", 0) + 1,
    "node_history": ["manifest_validator"],
}
```

---

## 7. Environment and Configuration

### Starting services (run in WSL each session)

```bash
# Terminal 1 — Qdrant
cd ~/projects/kube-assistant
docker compose up qdrant -d

# Terminal 2 — Backend
cd ~/projects/kube-assistant/backend
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 3 — Frontend
cd ~/projects/kube-assistant/frontend
npm run dev
```

Verify everything is up:
```bash
curl -s http://127.0.0.1:8000/api/v1/system/diagnostics | python3 -m json.tool
```

### Key .env values (not committed — recreate if lost)

```bash
OLLAMA_BASE_URL=http://172.30.48.1:11434
LLM_MODEL=qwen3:4b
EMBED_MODEL=nomic-embed-text
DATABASE_URL=sqlite+aiosqlite:////home/praveen/projects/kube-assistant/data/sqlite/kube_assistant.db
QDRANT_URL=http://localhost:6333
KUBECONFIG_PATH=/home/praveen/projects/kube-assistant/data/assistant-kubeconfig.yaml
KUBERNETES_CONTEXT=kind-kube-assistant
PERMITTED_NAMESPACES=dev,staging
LOG_FORMAT=console
LOG_LEVEL=INFO
```

If Ollama stops being reachable, the WSL gateway IP may have changed. Find the new one:
```bash
ip route | grep default | awk '{print $3}'
# Update .env: OLLAMA_BASE_URL=http://<new-ip>:11434
```

### Python packages installed in .venv

All of these are confirmed installed:
- fastapi, uvicorn, pydantic, pydantic-settings
- sqlalchemy[asyncio], aiosqlite, alembic
- httpx, pyyaml, structlog, python-multipart
- kubernetes, tenacity, aiofiles
- qdrant-client (1.20.0), fastembed (0.9.1)
- pymupdf (2.2), beautifulsoup4, lxml
- langgraph (1.2.24), langchain-core (1.8.5)

### Infrastructure

- kind cluster: `kind-kube-assistant`, 3 nodes, Kubernetes v1.30.0
- kubeconform: v0.6.6 at `/usr/local/bin/kubeconform`
- Kubernetes docs: 190 documents ingested from kubernetes/website (v1.32) into Qdrant

---

## 8. Important Files

| File | Purpose |
|---|---|
| `backend/app/main.py` | FastAPI app factory, lifespan, router registration |
| `backend/app/agents/graph.py` | LangGraph DAG — all routing logic here |
| `backend/app/agents/state.py` | WorkflowState TypedDict — the data contract between all nodes |
| `backend/app/core/config.py` | All settings, .env discovery, Ollama URL validation |
| `backend/app/llm/client.py` | Ollama HTTP client, WSL2 endpoint discovery, inference semaphore |
| `backend/app/rag/qdrant_client.py` | Qdrant operations using query_points() (not deprecated search()) |
| `backend/app/rag/ingestion/pipeline.py` | Document ingestion orchestrator |
| `backend/app/rag/retrieval/retriever.py` | Hybrid retrieval with RRF |
| `backend/app/kubernetes/reader.py` | All read-only Kubernetes operations |
| `backend/app/kubernetes/validator.py` | kubeconform + structural manifest validation |
| `backend/app/agents/nodes/manifest_generator.py` | LLM-based YAML generation |
| `backend/app/api/routes/chat.py` | Chat SSE endpoint, runs LangGraph graph |
| `scripts/setup-kind.sh` | Creates kind cluster, RBAC, exports kubeconfig |
| `.env` | Local config (not committed) — must exist in project root |
| `data/assistant-kubeconfig.yaml` | kind cluster kubeconfig (not committed) |

---

## 9. Git State

```
Branch: main
Latest commit: b12abc1
Working tree: clean (no uncommitted changes)
Remote: origin → https://github.com/praveenksarathi/kube-assistant.git
```

Commit history (most recent first):
```
b12abc1  feat: Milestone 6 - manifest generation and validation
a5e0de5  feat: Milestone 5 - Kubernetes integration
11441b5  feat: Milestone 4 - LangGraph agent workflow
f0bef15  fix: use query_points() instead of deprecated search() for qdrant-client 1.20
73046fc  fix: disable Qdrant client version compatibility check
b47a1d4  fix: upgrade Qdrant image to v1.13.6 to match qdrant-client 1.20.0
a91f0ff  feat: Milestone 3 - complete RAG pipeline
```

---

## 10. Immediate Next Steps for the Next Session

### Step 1 — Start the environment (5 minutes)

```bash
# WSL terminal
cd ~/projects/kube-assistant
docker compose up qdrant -d
cd backend && source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Pull latest code:
```bash
cd ~/projects/kube-assistant && git pull origin main
```

### Step 2 — Fix BUG-003 (2 minutes)

In `backend/app/agents/nodes/manifest_validator.py`, change the return statement to increment the retry counter:

```python
return {
    "validation_results": result_dict,
    "validation_retry_count": state.get("validation_retry_count", 0) + 1,
    "node_history": ["manifest_validator"],
}
```

### Step 3 — Test M6 (10 minutes)

Run the two curl tests from Section 4 above. Fix any errors before proceeding.

Also test via chat:
```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Generate Kubernetes manifests for a Python FastAPI app called my-api running on port 8000 with image my-api:1.0.0"}' \
  --no-buffer | grep -E "^event:|manifest|validation"
```

### Step 4 — Begin M7 (Controlled Deployment)

Start with `backend/app/security/approval.py`. See Section 5 above for the full M7 task list.

---

## 11. Instructions for the Next Kiro Agent

**Do not re-implement anything from M1–M5. All of that is working.**

**M6 is committed but untested. Test it first (Step 3 above) before writing any new code.**

The most important architectural constraints to respect:
1. The LLM cannot trigger Kubernetes mutations — only the approval token can unlock execution
2. All Kubernetes operations use the Python client, never shell commands
3. The `.env` file is not committed — it must exist locally with the correct Ollama IP
4. `get_settings()` is cached with `@lru_cache` — settings changes require server restart
5. The Qdrant client uses `query_points()` not the deprecated `search()` method
6. The inference semaphore limits to 1 concurrent LLM call — this is intentional for VRAM

**The next milestone is M7: Controlled Deployment.** The core of M7 is:
- `approval.py`: generate a SHA-256 token bound to manifest_hash + cluster + namespace + operation
- `approval_manager.py` node: emit `approval_required` SSE event, store Deployment record, suspend graph
- `kubernetes_executor.py` node: validate token before applying, use `kubernetes.utils.create_from_dict`
- `deployment_verifier.py` node: poll rollout status, stream SSE status events
- `POST /api/v1/deployments/{id}/approve` endpoint
- `ApprovalCard.tsx` frontend component

The approval flow is the security boundary of the entire application. The token must be:
- Server-side generated (never LLM-generated)
- Single-use (marked "consumed" after execution)
- Invalidated if manifest content changes after approval
