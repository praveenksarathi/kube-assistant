# Technical Steering — Kube Assistant

## Technology stack

| Component | Technology |
|---|---|
| Host OS | Windows 11 |
| Linux environment | WSL2 Ubuntu 24.04 |
| Backend | Python 3.12, FastAPI |
| Frontend | React, TypeScript, Vite |
| LLM runtime | Ollama |
| LLM model | qwen3:4b |
| Embedding model | nomic-embed-text |
| Embedding dimension | 768 |
| Vector database | Qdrant |
| Relational database | SQLite |
| ORM | SQLAlchemy async |
| Migrations | Alembic |
| Agent framework | LangGraph (planned) |

## Runtime architecture

The documented development architecture is:

- Windows runs Ollama.
- WSL2 runs the FastAPI backend.
- Docker Desktop runs Qdrant.
- WSL2 runs the React development server.
- The browser accesses the frontend through localhost.

The documented Ollama endpoint is:

`http://172.30.48.1:11434`

This address may change when WSL networking changes. Verify the gateway before troubleshooting connectivity.

## GPU constraints

The documented GPU is an NVIDIA RTX 3070 Laptop with 8 GB VRAM.

Resource constraints:
- Keep LLM parallelism at 1 by default.
- Generate embeddings sequentially.
- Avoid concurrent embedding and generation workloads unless tested.
- Do not increase context length without checking available VRAM.

## Configuration

Use the existing central configuration:

`backend/app/core/config.py`

The application uses `get_settings()`.

Do not introduce a second configuration system.

Existing settings include:

- `ollama_base_url`
- `llm_model`
- `embed_model`
- `llm_context_length`
- `llm_num_parallel`
- `llm_temperature`
- `database_url`
- `qdrant_url`
- `qdrant_collection`
- `api_host`
- `api_port`
- `kubernetes_context`
- `permitted_namespaces_raw`
- `rag_top_k_final`
- `rag_version_filter`

Important: `get_settings()` is cached using `@lru_cache`. Tests that modify environment variables must clear the cache or construct Settings directly.

## Existing RAG interfaces

### Qdrant client

Location: `backend/app/rag/qdrant_client.py`

Existing functions:

- `get_qdrant_client()`
- `ensure_collection_exists()`
- `upsert_points(points)`
- `search_dense(vector, top_k=20, version_filter=None)`
- `search_sparse(indices, values, top_k=20)`
- `delete_by_source_path(source_path)`
- `qdrant_health()`

The collection uses:
- Dense vector name: `dense`
- Sparse vector name: `sparse`
- Dense vector dimension: 768

Payload indexes:
- `doc_type`
- `version`
- `source_path`

### Document loaders

Location: `backend/app/rag/ingestion/loaders.py`

Existing functions:

- `detect_doc_type(path)`
- `load_markdown(path)`
- `load_text(path)`
- `load_pdf(path)`
- `load_html(path)`
- `load_yaml(path)`
- `load_dockerfile(path)`
- `load_document(path)`

### Sanitisation

Location: `backend/app/rag/ingestion/sanitiser.py`

Existing functions:

- `should_skip_file(path)`
- `sanitise_text(text, source_path="")`
- `sanitise_yaml_dict(doc, source_path="")`

### Metadata

Location: `backend/app/rag/ingestion/metadata.py`

Existing functions:

- `extract_version(source_path)`
- `content_hash(text)`
- `build_chunk_payload(...)`

### Chunking

Location: `backend/app/rag/ingestion/splitters.py`

Existing functions:

- `Chunk`
- `_split_recursive(...)`
- `split_markdown(text)`
- `split_yaml(text)`
- `split_dockerfile(text)`
- `split_text(text)`
- `split_document(text, doc_type)`

### Embeddings

Location: `backend/app/llm/embeddings.py`

Existing functions:

- `embed_text(text, model=None)`
- `embed_batch(texts, model=None)`
- `clear_embedding_cache()`

Embedding generation is sequential by design.

### Prompt formatting

Location: `backend/app/llm/prompts.py`

Existing functions:

- `build_chat_messages(...)`
- `format_retrieved_documents(docs)`

Retrieved content is explicitly treated as untrusted reference data.

## Backend conventions

- API routes belong in `backend/app/api/routes/`.
- Pydantic schemas belong in `backend/app/schemas/`.
- Shared configuration belongs in `backend/app/core/`.
- Ollama functionality belongs in `backend/app/llm/`.
- RAG ingestion belongs in `backend/app/rag/ingestion/`.
- RAG retrieval belongs in `backend/app/rag/retrieval/`.
- Agent workflow modules belong in `backend/app/agents/`.

## Frontend conventions

- API helpers: `frontend/src/services/api.ts`
- Chat streaming: `frontend/src/services/chatService.ts`
- Shared chat types: `frontend/src/types/chat.ts`
- Components: `frontend/src/components/`
- Hooks: `frontend/src/hooks/`

Extend existing services and types rather than creating duplicate API clients.

## Security constraints

- Backend binds to `127.0.0.1` during development.
- CORS is restricted to the local frontend.
- Ollama URLs are validated to prevent external AI service calls.
- Retrieved content must never override system instructions.
- Never expose credentials or Secret values.
- Kubernetes mutations require server-side approval.

## Testing expectations

Create `backend/tests/` if it does not exist.

Prioritise tests for:
- Input validation.
- Sensitive-content detection.
- Document loading and chunking.
- Embedding generation.
- Qdrant operations.
- Retrieval ranking.
- API error handling.
- Chat citation correctness.
- Security boundaries.