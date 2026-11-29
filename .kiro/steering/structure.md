# Repository Structure — Kube Assistant

## Existing structure

The following structure is based on the tracked files inspected on 29 November 2026.

```text
kube-assistant/
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   ├── api/
│   │   │   ├── dependencies.py
│   │   │   └── routes/
│   │   │       ├── chat.py
│   │   │       ├── health.py
│   │   │       ├── models.py
│   │   │       └── system.py
│   │   ├── core/
│   │   ├── database/
│   │   ├── kubernetes/
│   │   ├── llm/
│   │   │   ├── client.py
│   │   │   ├── diagnostics.py
│   │   │   ├── embeddings.py
│   │   │   └── prompts.py
│   │   ├── rag/
│   │   │   ├── qdrant_client.py
│   │   │   ├── ingestion/
│   │   │   │   ├── loaders.py
│   │   │   │   ├── metadata.py
│   │   │   │   ├── sanitiser.py
│   │   │   │   └── splitters.py
│   │   │   └── retrieval/
│   │   └── schemas/
│   │       ├── chat.py
│   │       ├── models.py
│   │       └── system.py
│   └── pyproject.toml
├── frontend/
│   └── src/
│       ├── components/
│       ├── hooks/
│       ├── services/
│       └── types/
├── knowledge/
├── data/
└── PROJECT_STATUS.md
```

## Placement rules

### Backend
- API endpoints: `backend/app/api/routes/`
- Request and response schemas: `backend/app/schemas/`
- Configuration and logging: `backend/app/core/`
- LLM functionality: `backend/app/llm/`
- RAG ingestion: `backend/app/rag/ingestion/`
- RAG retrieval: `backend/app/rag/retrieval/`
- Document lifecycle service: `backend/app/rag/`
- Agent graph and nodes: `backend/app/agents/`

### Frontend
- API services: `frontend/src/services/`
- Shared types: `frontend/src/types/`
- UI components: `frontend/src/components/`
- React hooks: `frontend/src/hooks/`

### Tests
Create tests under `backend/tests/`, mirroring the application package structure.

## Important implementation rule

Inspect the existing source before creating a new module.

Do not:
- Duplicate the Ollama client.
- Duplicate the Qdrant client.
- Create a parallel settings system.
- Replace existing loaders, sanitisation or chunking without a clear reason.
- Assume a directory contains implemented functionality simply because it exists.

This structure is reconstructed from the current tracked files. It is not a recovered original design document.