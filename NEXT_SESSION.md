# Next Session Handover — Kube Assistant

**Last updated:** 2025-11  
**Git branch:** main  
**Latest commit:** de89fd2 — fix: explicitly request both Deployment and Service in generation prompt  
**Repository:** https://github.com/praveenksarathi/kube-assistant  
**WSL path:** /home/praveen/projects/kube-assistant  
**Working tree:** Clean — no uncommitted changes

---

## 1. Project Overview

A fully local, AI-powered Kubernetes deployment assistant. Users describe what they want in natural language. The assistant classifies intent, retrieves relevant documentation from Qdrant RAG, generates Kubernetes manifests, validates them with kubeconform, requires human approval before any cluster mutation, then deploys and verifies the rollout. Everything runs locally — Ollama on Windows for GPU inference, backend in WSL2, kind cluster for Kubernetes.

---

## 2. Current Architecture

```
Windows 11
├── Ollama (native, GPU-accelerated)   → http://172.30.48.1:11434
│   ├── qwen3:4b                       (LLM, ~2.5 GB VRAM)
│   └── nomic-embed-text               (embeddings, ~300 MB VRAM)
└── WSL2 / Ubuntu 24.04
    ├── FastAPI backend                → http://127.0.0.1:8000
    ├── React frontend                 → http://127.0.0.1:3000
    └── Docker
        ├── Qdrant v1.13.6             → http://127.0.0.1:6333
        └── kind cluster (v1.30.0)
            ├── kube-assistant-control-plane
            ├── kube-assistant-worker
            └── kube-assistant-worker2
```

**LangGraph workflow (fully implemented and verified):**
```
intent_classifier
    ↓ (deployment intents)
context_resolver
    ↓ (if workspace_path set)
app_analyser  [optional]
    ↓
rag_retriever
    ↓ (deployment_execution intent — always)
manifest_generator
    ↓
manifest_validator  (kubeconform + structural checks)
    ↓ (passed=true)
approval_manager  → emits approval_required SSE event
    ↓ [SUSPEND — POST /api/v1/deployments/{id}/approve]
[approval recorded in DB]
    ↓ [immediately on approval]
apply_manifests() → Kubernetes Python client
    ↓
get_deployment_status() → rollout check
    ↓
response_generator → SSE tokens → done
```

**All other intents (general questions, resource inspection, troubleshooting):**
```
intent_classifier → rag_retriever → response_generator
```

---

## 3. Completed Milestones — All Verified

| Milestone | Status | Verification |
|---|---|---|
| M1: Foundation (FastAPI, SQLite, health, diagnostics) | ✅ | Server starts, `/api/health` 200 |
| M2: Ollama + streaming chat + React UI | ✅ | Tokens stream to browser |
| M3: RAG pipeline (ingest, hybrid retrieval, citations) | ✅ | 190 K8s docs ingested, cited in responses |
| M4: LangGraph agent workflow | ✅ | Intent classified, RAG retrieval, cited responses |
| M5: Kubernetes integration (read-only) | ✅ | kind cluster connected, namespaces/pods returned |
| M6: Manifest generation + kubeconform validation | ✅ | `passed: true`, Deployment + Service generated |
| M7: Approval workflow + deployment execution | ✅ | Full end-to-end: chat → approval_required → approve → kind resources created |

**M7 verified end-to-end test result:**
- Sent: `"Deploy a Python FastAPI app called my-api with image my-api:1.0.0 on port 8000 to the dev namespace"`
- Pipeline: intent_classifier → context_resolver → rag_retriever → manifest_generator → manifest_validator → approval_manager
- `approval_required` SSE event fired with `deployment_id`
- `POST /api/v1/deployments/{id}/approve` with `decision: approve`
- Response: `"status": "succeeded", "message": "Deployment executed successfully. 2 resource(s) applied to namespace 'dev'. Replicas: 0/1 ready."`
- `kubectl get all -n dev` confirmed: Deployment, Service, ReplicaSet, Pod all created
- Pod showed `ImagePullBackOff` (expected — `my-api:1.0.0` is a test image that doesn't exist)

---

## 4. Remaining Work

### M8 — Troubleshooting (next milestone)

The troubleshooter node diagnoses failing pods and suggests fixes.

**Files to create:**
- `backend/app/agents/nodes/troubleshooter.py`

**Behaviour:**
1. Triggered when `intent == "troubleshooting"` OR when `deployment_verifier` detects failure
2. Retrieve pod logs: `get_pod_logs(namespace, pod_name)`
3. Retrieve events: `list_events(namespace, field_selector=f"involvedObject.name={pod_name}")`
4. Run RAG retrieval for the error pattern (e.g. `"CrashLoopBackOff kubernetes troubleshooting"`)
5. Build LLM prompt: logs + events + retrieved docs → structured diagnosis
6. Output: likely causes ranked by confidence, recommended fix, optional corrective manifest
7. If corrective manifest generated → route through manifest_validator → approval_manager

**Add to graph.py:**
- `troubleshooter` node
- `route_after_troubleshooter` → response_generator
- For `troubleshooting` intent: context_resolver → rag_retriever → troubleshooter → response_generator
- For deployment failure: deployment_verifier → troubleshooter → response_generator

### M9 — Polish and Documentation

- **Frontend pages** (currently only chat works):
  - `DocumentsPage.tsx` — list ingested docs, ingest new ones, delete
  - `ClusterDashboard.tsx` — namespace/pod/deployment overview with status badges
  - `DeploymentHistoryPage.tsx` — table of past deployments with status and manifests
- **PowerShell scripts**: `scripts/start.ps1`, `scripts/stop.ps1`, `scripts/diagnostics.ps1`
- **Documentation**: `README.md`, `docs/architecture.md`, `docs/setup.md`, `docs/security.md`

---

## 5. Known Issues

| ID | Description | Severity | Location |
|---|---|---|---|
| BUG-001 | The `approval_manager` node needs `db_session` to create the Deployment DB record. It currently runs twice — once in the graph (without db, so deployment_id is None) and once manually in chat.py with db. This means the `deployment_id` in the approval_required SSE is from the second call. Works but is architecturally messy. | Low | `chat.py`, `approval_manager.py` |
| BUG-002 | Frontend `ApprovalCard` component is written but not tested in browser. The `approval_required` SSE event fires, `useChat.ts` handles it, `MessageBubble.tsx` renders it — but the actual approve/reject button flow in the browser has not been verified end-to-end. | Medium | `frontend/src/components/approval/` |
| BUG-003 | Intent classifier occasionally returns empty JSON (LLM loading delay). Falls back to keyword matching which works but loses entity extraction. Mitigation: regex extraction runs regardless, so `image` and `app_name` are usually found. | Low | `intent_classifier.py` |
| BUG-004 | The LLM sometimes generates only a Service without a Deployment despite the prompt explicitly requesting both. The YAML extractor filters by valid Kubernetes docs — if the Deployment has a schema error it gets dropped. The prompt was improved but occasional failures still occur. If generation fails, retry by sending the message again. | Medium | `manifest_generator.py` |
| BUG-005 | Deployment verification in the approval endpoint only checks status once immediately after apply. For slow-starting containers, `ready_replicas` will be 0/1 even though the deployment will eventually succeed. The `deployment_verifier` node exists for the full polling loop but isn't called from the approval endpoint. | Low | `deployments.py` |

---

## 6. Important Files

| File | Purpose |
|---|---|
| `backend/app/agents/graph.py` | LangGraph DAG — all routing logic, single source of truth for workflow |
| `backend/app/agents/state.py` | WorkflowState TypedDict — data contract between all nodes |
| `backend/app/main.py` | FastAPI app factory, router registration, Qdrant init at startup |
| `backend/app/core/config.py` | Settings from .env, Ollama URL validation, `@lru_cache` |
| `backend/app/llm/client.py` | Ollama HTTP client, WSL2 gateway discovery, inference semaphore |
| `backend/app/rag/qdrant_client.py` | Qdrant operations — uses `query_points()` NOT deprecated `search()` |
| `backend/app/rag/ingestion/pipeline.py` | Document ingestion orchestrator |
| `backend/app/rag/retrieval/retriever.py` | Hybrid retrieval (semantic + BM25) with RRF |
| `backend/app/kubernetes/reader.py` | All read-only Kubernetes operations |
| `backend/app/kubernetes/writer.py` | Write operations (apply_manifests, scale, restart) |
| `backend/app/kubernetes/validator.py` | kubeconform + structural manifest validation |
| `backend/app/security/approval.py` | Token generation, validation, single-use consumption |
| `backend/app/api/routes/deployments.py` | Approval endpoint — executes immediately on approve |
| `backend/app/api/routes/chat.py` | Chat SSE endpoint, runs LangGraph graph |
| `backend/app/agents/nodes/manifest_generator.py` | LLM-based YAML generation with retry |
| `scripts/setup-kind.sh` | Creates kind cluster, RBAC, exports kubeconfig |
| `.env` | Local config (not committed — must exist) |
| `data/assistant-kubeconfig.yaml` | kind cluster kubeconfig (not committed) |

---

## 7. Environment

### Starting services (every session)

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

### .env values (not committed — recreate if lost)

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
APPROVAL_TOKEN_EXPIRY_MINUTES=30
MAX_MANIFEST_RETRY=2
RAG_TOP_K_FINAL=8
```

If Ollama stops being reachable after a Windows reboot (IP may change):
```bash
ip route | grep default | awk '{print $3}'
# Update: OLLAMA_BASE_URL=http://<new-ip>:11434
```

### Infrastructure state

- kind cluster: 3 nodes (control-plane + 2 workers), Kubernetes v1.30.0, running
- Qdrant: 190 Kubernetes docs ingested from kubernetes/website repo (v1.32)
- kubeconform: v0.6.6 at `/usr/local/bin/kubeconform`
- Python packages: all installed in `.venv` including langgraph 1.2.24, qdrant-client 1.20.0, fastembed 0.9.1

---

## 8. Immediate Next Steps

### Step 1 — Start and verify (5 minutes)

```bash
cd ~/projects/kube-assistant && git pull origin main
docker compose up qdrant -d
cd backend && source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify:
```bash
curl -s http://127.0.0.1:8000/api/health
curl -s http://127.0.0.1:8000/api/v1/kubernetes/health | python3 -m json.tool
```

### Step 2 — Verify M7 still works (5 minutes)

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Deploy an app called test-app with image nginx:1.25 on port 80 to the dev namespace"}' \
  --no-buffer | grep "^event:" | head -10
```

Confirm `event: approval_required` appears. Grab the deployment_id and approve:

```bash
curl -s http://127.0.0.1:8000/api/v1/deployments/history | python3 -m json.tool | grep '"id"' | head -1
# Use that ID:
curl -s -X POST http://127.0.0.1:8000/api/v1/deployments/{ID}/approve \
  -H "Content-Type: application/json" \
  -d '{"decision": "approve"}' | python3 -m json.tool
kubectl --context kind-kube-assistant get all -n dev
# Clean up after:
kubectl --context kind-kube-assistant delete deployment test-app -n dev 2>/dev/null; kubectl --context kind-kube-assistant delete service test-app -n dev 2>/dev/null
```

### Step 3 — Begin M8 (Troubleshooting)

Create `backend/app/agents/nodes/troubleshooter.py`. The node should:

1. Accept `WorkflowState` with `cluster_context`, `intent_entities` (pod name or deployment name)
2. Call `get_pod_logs(namespace, pod_name)` and `list_events(namespace)`  
3. Call `retrieve(query="kubernetes " + error_reason + " troubleshooting")` for RAG context
4. Build LLM prompt: logs + events + docs → ask for root cause + recommended fix
5. If fix requires a manifest change → set `generated_manifests` and return to `manifest_validator`
6. Otherwise → return diagnosis to `response_generator`

Wire it into `graph.py`:
- For `troubleshooting` intent: `context_resolver → rag_retriever → troubleshooter → response_generator`
- For deployment failure detected by `deployment_verifier`: `deployment_verifier → troubleshooter → response_generator`

---

## 9. Instructions for the Next Kiro Agent

**Do not re-implement anything from M1–M7. All verified and working.**

**Start by verifying the environment runs** (Step 1 above), then confirm M7 still works (Step 2), then write the troubleshooter node (Step 3).

**Critical architectural constraints:**
1. LLM cannot trigger Kubernetes mutations — only approval token unlocks execution
2. All k8s operations use Python client (`app/kubernetes/reader.py`, `app/kubernetes/writer.py`), never shell
3. `get_settings()` is `@lru_cache` — `.env` changes require server restart
4. Qdrant uses `query_points()` not deprecated `search()` — do not change this
5. The inference semaphore in `app/llm/client.py` limits to 1 concurrent LLM call — intentional for VRAM
6. The `.env` file has the Ollama IP (`172.30.48.1`) which may change after Windows reboot

**The LangGraph graph is defined entirely in `backend/app/agents/graph.py`.** All routing decisions are Python functions in that file. When adding M8 nodes, add the node to `build_graph()` and add a routing function. Do not put routing logic inside node files.

**Git workflow:** PowerShell `git` commands in this environment are unreliable for output. Use WSL for all git operations:
```bash
cd ~/projects/kube-assistant
git add .
git commit -m "message"
git push origin main
```
