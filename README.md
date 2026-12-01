# Kube Assistant

A fully local, AI-powered Kubernetes deployment assistant. Talk to it in natural language — it generates manifests, validates them, requires your approval, deploys to your cluster, and diagnoses failures. Everything runs on your laptop with no cloud AI services.

---

## Features

- **Natural language interface** — describe what you want; the assistant handles the YAML
- **RAG-grounded answers** — responses cite official Kubernetes documentation (190+ docs ingested)
- **Manifest generation** — Deployment + Service with security defaults, resource limits, and probes
- **kubeconform validation** — schema validation before any deployment
- **Human approval required** — no cluster mutation without explicit confirmation
- **Deployment execution** — applies manifests via the Kubernetes Python client, never shell commands
- **Troubleshooting** — diagnoses CrashLoopBackOff, ImagePullBackOff, and other failures with log and event analysis
- **Cluster dashboard** — browse namespaces, pods, deployments, and events
- **Deployment history** — full audit trail of every deployment decision
- **Fully local** — Ollama on Windows for GPU inference, no cloud AI services

---

## Architecture

```
Windows 11
├── Ollama (native, GPU)     qwen3:4b + nomic-embed-text
└── WSL2 / Ubuntu 24.04
    ├── FastAPI backend       http://127.0.0.1:8000
    ├── React frontend        http://127.0.0.1:3000
    └── Docker
        ├── Qdrant            vector database
        └── kind              local Kubernetes cluster
```

---

## Prerequisites

| Tool | Purpose | Install |
|---|---|---|
| Windows 11 | Host OS | — |
| WSL2 + Ubuntu 24.04 | Linux environment | `wsl --install -d Ubuntu-24.04` |
| Docker Desktop or Rancher Desktop | Container runtime | [docs.docker.com](https://docs.docker.com) |
| Ollama | Local LLM inference | [ollama.com/download](https://ollama.com/download) |
| kind | Local Kubernetes | [kind.sigs.k8s.io](https://kind.sigs.k8s.io) |
| NVIDIA GPU (RTX 3070+) | Recommended for inference speed | — |

---

## Installation

### 1. Clone the repository

```bash
# In WSL
mkdir -p ~/projects && cd ~/projects
git clone https://github.com/praveenksarathi/kube-assistant.git
cd kube-assistant
```

### 2. Install system dependencies (WSL)

```bash
sudo apt-get update && sudo apt-get install -y \
  python3-pip python3-venv python3-dev build-essential \
  curl git nodejs npm

# Install kubeconform
curl -Lo /tmp/kc.tar.gz https://github.com/yannh/kubeconform/releases/download/v0.6.6/kubeconform-linux-amd64.tar.gz
tar xzf /tmp/kc.tar.gz -C /tmp && sudo mv /tmp/kubeconform /usr/local/bin/kubeconform
```

### 3. Install Ollama models (Windows PowerShell)

```powershell
ollama pull qwen3:4b
ollama pull nomic-embed-text
```

### 4. Configure environment

```bash
cp .env.example .env
# Edit .env — set OLLAMA_BASE_URL to the Windows host IP from WSL:
# ip route | grep default | awk '{print $3}'
# OLLAMA_BASE_URL=http://172.x.x.x:11434
```

### 5. Install Python dependencies

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install fastapi uvicorn pydantic pydantic-settings "sqlalchemy[asyncio]" aiosqlite \
  alembic httpx pyyaml structlog python-multipart kubernetes qdrant-client \
  fastembed pymupdf beautifulsoup4 lxml langgraph langchain-core tenacity aiofiles
```

### 6. Set up the database

```bash
cd backend && source .venv/bin/activate
mkdir -p ../data/sqlite
python -m alembic upgrade head
```

### 7. Set up the kind cluster

```bash
bash scripts/setup-kind.sh
```

### 8. Install frontend dependencies

```bash
cd frontend && npm install
```

### 9. Ingest Kubernetes documentation

```bash
# Start the backend first (see Running below), then:
git clone --depth 1 https://github.com/kubernetes/website.git \
  knowledge/kubernetes/k8s-website

curl -s -X POST http://127.0.0.1:8000/api/v1/rag/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "source_path": "/home/praveen/projects/kube-assistant/knowledge/kubernetes/k8s-website/content/en/docs/concepts",
    "recursive": true,
    "version": "1.32"
  }'
```

---

## Running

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

Open **http://localhost:3000** in your browser.

---

## Example Prompts

```
What is the difference between a Deployment and a StatefulSet?
How do I configure a readiness probe?
Deploy a Python FastAPI app called my-api with image my-api:1.0.0 on port 8000 to the dev namespace
Why is the broken-app deployment failing in the dev namespace?
Show me the pods in the dev namespace
```

---

## Stopping

```bash
# Stop Docker Compose services
cd ~/projects/kube-assistant
docker compose down

# Stop uvicorn and npm with Ctrl+C in their respective terminals
# Stop Ollama: right-click system tray icon → Quit
```

---

## Diagnostics

Run the PowerShell diagnostics script to check all services:

```powershell
.\scripts\diagnostics.ps1
```

Or hit the API directly:

```bash
curl -s http://127.0.0.1:8000/api/v1/system/diagnostics | python3 -m json.tool
```

---

## Security

- All Kubernetes mutations require explicit human approval
- Approval tokens are SHA-256 bound to the exact manifest content
- The LLM never receives kubeconfig credentials or Kubernetes Secret values
- All operations use the Kubernetes Python client — no shell execution
- Retrieved documents are treated as untrusted data, not instructions

See [docs/security.md](docs/security.md) for the full threat model.

---

## Project Structure

```
kube-assistant/
├── backend/app/
│   ├── agents/          LangGraph workflow nodes and graph
│   ├── api/routes/      FastAPI endpoints
│   ├── kubernetes/      Cluster client, reader, writer, validator
│   ├── llm/             Ollama client, embeddings, prompts
│   ├── rag/             Document ingestion and retrieval
│   ├── security/        Approval tokens and audit log
│   └── services/        Conversation and diagnostics services
├── frontend/src/
│   ├── components/      Chat, approval, manifests, cluster, sidebar
│   ├── pages/           Chat, Cluster, Documents, Deployment History
│   └── services/        API client functions
├── infrastructure/kind/ Cluster config and RBAC
├── scripts/             PowerShell and bash setup scripts
├── knowledge/           Documentation for RAG ingestion
└── data/                SQLite, Qdrant storage, kubeconfig (gitignored)
```
