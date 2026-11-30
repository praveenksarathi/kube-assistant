# Next Session Handover — Kube Assistant

**Last updated:** 2025-11  
**Git branch:** main  
**Latest commit:** a253ec9 — fix: always route deployment_execution to manifest_generator; remove NamedVector import; fix validator passed logic  
**Repository:** https://github.com/praveenksarathi/kube-assistant  
**WSL path:** /home/praveen/projects/kube-assistant  
**Working tree:** Clean — no uncommitted changes

---

## 1. Project Overview

A fully local, AI-powered Kubernetes deployment assistant. Users describe what they want in natural language. The assistant classifies intent, retrieves relevant documentation from Qdrant RAG, generates Kubernetes manifests, validates them with kubeconform, requires human approval before any cluster mutation, then deploys and verifies the rollout. Everything runs locally — Ollama on Windows, backend in WSL2, kind cluster for Kubernetes.

---

## 2. Current Architecture

```
Windows 11
├── Ollama (native, GPU)          → http://172.30.48.1:11434
│   ├── qwen3:4b
│   └── nomic-embed-text
└── WSL2 / Ubuntu 24.04
    ├── FastAPI backend           → http://127.0.0.1:8000
    ├── React frontend            → http://127.0.0.1:3000
    └── Docker
        ├── Qdrant v1.13.6        → http://127.0.0.1:6333
        └── kind cluster (v1.30.0, 3 nodes)
```

**LangGraph workflow (current state):**
```
intent_classifier
    ↓
context_resolver  (for deployment/k8s intents)
    ↓
app_analyser  (only if workspace_path provided)
    ↓
rag_retriever
    ↓
manifest_generator  (for deployment_execution intent — ALWAYS)
    ↓
manifest_validator  (kubeconform + structural checks)
    ↓
approval_manager  (emits approval_required SSE, creates DB record)
    ↓
[SUSPENDED — awaiting POST /api/v1/deployments/{id}/approve]
    ↓
kubernetes_executor  (apply_manifests via Python client)
    ↓
deployment_verifier  (polls rollout status)
    ↓
response_generator
```

---

## 3. Completed Milestones

| Milestone | Status | Verified |
|---|---|---|
| M1: Foundation (FastAPI, SQLite, health, diagnostics) | ✅ | Yes |
| M2: Ollama integration, streaming chat, React UI | ✅ | Yes |
| M3: RAG pipeline (ingest, hybrid retrieval, citations) | ✅ | Yes |
| M4: LangGraph agent workflow | ✅ | Yes |
| M5: Kubernetes integration (read-only) | ✅ | Yes |
| M6: Manifest generation + kubeconform validation | ✅ | Yes — `/api/v1/manifests/generate` returns `passed: true` |
| M7: Approval workflow (backend complete) | ✅ Code written | **NOT fully tested** |

---

## 4. Current Development State — Exactly Where We Stopped

The session ended while testing the **end-to-end deployment flow via chat**. The backend pipeline reaches `manifest_generator` → `manifest_validator` → `approval_manager`, but the **backend server needed a restart** to pick up the latest routing fix.

### Last test result (before restart)
```
event: status   ← intent_classifier
event: status   ← context_resolver
event: status   ← rag_retriever
[stopped here — not reaching manifest_generator]
```

### Why it stopped
The fix that makes `route_after_rag` always go to `manifest_generator` for deployment intents was committed (`a253ec9`) but the running server had not restarted yet. The fix IS in the code.

### What to do first
Restart the backend:
```bash
# In the uvicorn terminal — Ctrl+C, then:
cd ~/projects/kube-assistant/backend
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Then test:
```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Deploy a Python FastAPI app called my-api with image my-api:1.0.0 on port 8000 to the dev namespace"}' \
  --no-buffer | grep "^event:"
```

Expected output:
```
event: status    (intent_classifier)
event: status    (context_resolver)
event: status    (rag_retriever)
event: status    (manifest_generator)
event: status    (manifest_validator)
event: status    (approval_manager)
event: approval_required
event: status    (response_generator)
event: token
...
event: done
```

---

## 5. M7 Components — What Was Written

All M7 backend code is committed and pushed. Frontend components are also committed.

### Backend files created this session
| File | Purpose | Status |
|---|---|---|
| `backend/app/security/approval.py` | Token generation, validation, single-use consumption | ✅ Written |
| `backend/app/security/audit.py` | Append-only audit log writer | ✅ Written |
| `backend/app/kubernetes/writer.py` | apply_manifests, scale, restart via Python client | ✅ Written |
| `backend/app/agents/nodes/approval_manager.py` | Creates token, emits approval_required SSE | ✅ Written |
| `backend/app/agents/nodes/kubernetes_executor.py` | Blocked without valid approval | ✅ Written |
| `backend/app/agents/nodes/deployment_verifier.py` | Polls rollout, detects CrashLoopBackOff | ✅ Written |
| `backend/app/api/routes/deployments.py` | POST approve, GET history, GET detail | ✅ Written |
| `backend/app/schemas/deployment.py` | Approval/history Pydantic schemas | ✅ Written |

### Frontend files created this session
| File | Purpose | Status |
|---|---|---|
| `frontend/src/components/approval/ApprovalCard.tsx` | Approve/reject UI with manifest preview | ✅ Written |
| `frontend/src/components/manifests/ManifestViewer.tsx` | YAML syntax highlight, copy, download | ✅ Written |
| `frontend/src/services/deploymentService.ts` | submitApprovalDecision, getDeploymentHistory | ✅ Written |

### M7 flow explanation
1. User says "deploy X" via chat
2. Graph runs: intent → context → rag → manifest_generator → manifest_validator → approval_manager
3. `approval_manager` creates a `Deployment` DB record with status=pending, generates a secure token
4. Chat endpoint emits `approval_required` SSE event with deployment_id and manifest contents
5. Frontend renders `ApprovalCard` component inline in chat
6. User clicks Approve → `POST /api/v1/deployments/{id}/approve` with `decision: "approve"`
7. `process_approval_decision()` sets status=approved in DB
8. **THE RESUME STEP IS NOT YET IMPLEMENTED** — after approval, the graph needs to resume execution. Currently it stops at approval_manager. See Outstanding Tasks below.

---

## 6. Outstanding Tasks

### Immediate — complete M7 testing (do first)

**Step 1:** Restart the backend and confirm `approval_required` event fires:
```bash
# Ctrl+C uvicorn, then restart
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Step 2:** Test the approval endpoint directly:
```bash
# Get the deployment_id from the approval_required event, then:
curl -s -X POST http://127.0.0.1:8000/api/v1/deployments/{DEPLOYMENT_ID}/approve \
  -H "Content-Type: application/json" \
  -d '{"decision": "approve"}' | python3 -m json.tool
```

**Step 3:** Implement workflow resumption after approval.
Currently `approval_manager` routes to `response_generator` and the workflow ends. After the user approves, the `kubernetes_executor` and `deployment_verifier` nodes need to run. This requires either:
- A second chat message trigger that resumes the workflow with the approval status
- Or a background task that runs the executor after approval

**Recommended implementation:** When `POST /api/v1/deployments/{id}/approve` receives `decision=approve`, retrieve the saved manifest from the DB and run `kubernetes_executor` + `deployment_verifier` directly (not via graph), streaming results back via a new SSE endpoint or by polling the deployment status endpoint.

### M8 — Troubleshooting (after M7 is complete)
- Write `app/agents/nodes/troubleshooter.py`
- Pod diagnosis: logs + events + RAG retrieval for error patterns (CrashLoopBackOff, ImagePullBackOff)

### M9 — Polish
- PowerShell scripts: `start.ps1`, `stop.ps1`, `diagnostics.ps1`  
- Frontend pages: DocumentsPage, ClusterDashboard, DeploymentHistoryPage
- Full documentation: README, architecture.md, setup.md, security.md

---

## 7. Known Issues and Bugs

| ID | Description | Location | Status |
|---|---|---|---|
| BUG-001 | Workflow resumption after approval not implemented — executor/verifier nodes never run from chat flow | approval_manager.py, chat.py | Must fix in next session |
| BUG-002 | The `approval_manager` node needs `db_session` passed to it, but the graph runs nodes without db access. The chat endpoint re-runs it manually with db session — this is a workaround | chat.py | Workaround in place |
| BUG-003 | Intent classifier sometimes returns empty response (LLM loading delay) — falls back to keyword matching which works but loses entity extraction | intent_classifier.py | Low severity, works |
| BUG-004 | `push.bat` file may exist on Windows disk — delete it: `del "H:\study\kiro study\agentic-kubernetes\kube-assistant\push.bat"` | Root dir | Cosmetic |
| BUG-005 | Frontend doesn't yet render `approval_required` card in the browser UI — needs testing at `http://localhost:3000` | MessageBubble.tsx | Untested |

---

## 8. Environment

### Starting services
```bash
# Terminal 1 — Qdrant
cd ~/projects/kube-assistant
docker compose up qdrant -d

# Terminal 2 — Backend (MUST restart to pick up latest fix)
cd ~/projects/kube-assistant/backend
source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 3 — Frontend
cd ~/projects/kube-assistant/frontend
npm run dev
```

### .env values (not committed)
```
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

If Ollama stops being reachable:
```bash
ip route | grep default | awk '{print $3}'
# Update .env: OLLAMA_BASE_URL=http://<new-ip>:11434
```

### Python packages installed
All confirmed installed in `.venv`:
fastapi, uvicorn, pydantic, pydantic-settings, sqlalchemy[asyncio], aiosqlite, alembic, httpx, pyyaml, structlog, kubernetes, qdrant-client (1.20.0), fastembed (0.9.1), pymupdf, beautifulsoup4, lxml, langgraph (1.2.24), langchain-core (1.8.5)

### Infrastructure state
- kind cluster: running, 3 nodes, Kubernetes v1.30.0
- Qdrant: 190 Kubernetes docs ingested (v1.32)
- kubeconform: v0.6.6 at `/usr/local/bin/kubeconform`

---

## 9. Exact First Steps for Next Session

1. **Pull latest code:**
   ```bash
   cd ~/projects/kube-assistant && git pull origin main
   ```

2. **Start services** (see Section 8 above)

3. **Restart backend** (critical — the latest routing fix requires a fresh start):
   ```bash
   cd ~/projects/kube-assistant/backend
   source .venv/bin/activate
   uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```

4. **Test the full deployment flow:**
   ```bash
   curl -s -X POST http://127.0.0.1:8000/api/v1/chat \
     -H "Content-Type: application/json" \
     -d '{"message": "Deploy a Python FastAPI app called my-api with image my-api:1.0.0 on port 8000 to the dev namespace"}' \
     --no-buffer | grep "^event:"
   ```
   You should see `event: approval_required` in the output.

5. **Grab the deployment_id** from the approval_required event data and approve it:
   ```bash
   curl -s -X POST http://127.0.0.1:8000/api/v1/deployments/{ID}/approve \
     -H "Content-Type: application/json" \
     -d '{"decision": "approve"}'
   ```

6. **Implement workflow resumption** — write the execution logic that runs after approval (see BUG-001 above). This is the most important remaining M7 task.

---

## 10. Instructions for the Next Kiro Agent

**Do not re-implement anything from M1–M6. All verified.**

**M7 backend code is written and committed. The routing fix is in place. The backend just needs a restart.**

The single most important task is **BUG-001: workflow resumption after approval**. Currently the flow stops at `approval_manager`. After the user approves via `POST /api/v1/deployments/{id}/approve`, nothing else happens. The kubernetes_executor and deployment_verifier never run.

Recommended fix: in `backend/app/api/routes/deployments.py`, after `process_approval_decision()` returns with decision=approve, immediately:
1. Load the manifests from `deployment.manifest_json`
2. Call `apply_manifests(manifests, namespace)` from `kubernetes/writer.py`
3. Record the result in `deployment.execution_result_json`
4. Call `get_deployment_status()` to verify rollout
5. Return execution result in the approval response

This avoids needing to resume the LangGraph workflow and is simpler to implement and test.

**Architectural constraints to respect:**
- LLM cannot trigger mutations — only the approval token unlocks execution
- All k8s operations use Python client, never shell
- `get_settings()` is `@lru_cache` — settings changes require server restart
- Qdrant uses `query_points()` not deprecated `search()`
- Inference semaphore limits to 1 concurrent LLM call
