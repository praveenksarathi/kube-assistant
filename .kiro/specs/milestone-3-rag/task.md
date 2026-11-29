# Milestone 3 — RAG Implementation Tasks

Complete tasks incrementally. Inspect existing code before modifying it. Mark a task complete only after verification and tests.

## 3.0 — Environment and baseline

- [ ] Verify Git working tree and checkpoint.
- [ ] Activate WSL backend virtual environment.
- [ ] Verify installed `qdrant-client` version.
- [ ] Verify installed `fastembed` version.
- [ ] Verify PyMuPDF, BeautifulSoup and lxml imports.
- [ ] Verify Ollama connectivity from WSL.
- [ ] Verify embedding model availability.
- [ ] Verify Qdrant connectivity.
- [ ] Run existing backend checks.
- [ ] Run frontend build.
- [ ] Record baseline failures.

## 3.1 — Qdrant lifecycle

- [ ] Review collection schema against installed Qdrant client.
- [ ] Initialise Qdrant during application startup.
- [ ] Define startup failure/degraded-mode behaviour.
- [ ] Add Qdrant health reporting.
- [ ] Test collection creation.
- [ ] Test existing collection.
- [ ] Test Qdrant unavailable.

## 3.2 — Ingestion pipeline

- [ ] Define ingestion result models.
- [ ] Implement safe knowledge-directory discovery.
- [ ] Reuse existing file filtering.
- [ ] Reuse existing document loaders.
- [ ] Reuse sanitisation functions.
- [ ] Reuse document splitters.
- [ ] Generate stable document IDs.
- [ ] Generate stable chunk IDs.
- [ ] Build metadata payloads.
- [ ] Verify FastEmbed BM25 API.
- [ ] Implement sparse vector generation.
- [ ] Reuse sequential embedding generation.
- [ ] Validate dense vector dimension.
- [ ] Construct Qdrant points.
- [ ] Implement bounded upsert batches.
- [ ] Implement idempotent ingestion.
- [ ] Implement changed-document replacement.
- [ ] Return ingestion summaries.
- [ ] Add unit tests.

## 3.3 — Hybrid retrieval

- [ ] Implement semantic retrieval.
- [ ] Implement BM25 keyword retrieval.
- [ ] Implement RRF fusion.
- [ ] Implement result deduplication.
- [ ] Apply Kubernetes version filtering.
- [ ] Apply configured final top-k.
- [ ] Define stable result format.
- [ ] Add retrieval tests.

## 3.4 — Document management and API

- [ ] Implement document listing.
- [ ] Implement document deletion by ID.
- [ ] Ensure deletion removes all document chunks.
- [ ] Create `schemas/rag.py`.
- [ ] Create `api/routes/rag.py`.
- [ ] Mount RAG router in `main.py`.
- [ ] Implement ingestion endpoint.
- [ ] Implement document listing endpoint.
- [ ] Implement document deletion endpoint.
- [ ] Add optional diagnostic query endpoint.
- [ ] Add API tests.

## 3.5 — Chat integration

- [ ] Integrate retrieval into chat.
- [ ] Reuse existing prompt formatting.
- [ ] Preserve security instructions.
- [ ] Preserve conversation persistence.
- [ ] Preserve SSE streaming behaviour.
- [ ] Define retrieval failure behaviour.
- [ ] Add citation metadata to completion event.
- [ ] Test citation correctness.
- [ ] Test no-result behaviour.
- [ ] Test Qdrant failure behaviour.

## 3.6 — Frontend

- [ ] Add RAG TypeScript types.
- [ ] Extend existing API service.
- [ ] Add ingestion service function.
- [ ] Add document listing service function.
- [ ] Add document deletion service function.
- [ ] Build document management UI.
- [ ] Build citation component.
- [ ] Display citations in chat.
- [ ] Display loading and error states.
- [ ] Verify existing chat functionality.

## 3.7 — End-to-end verification

- [ ] Ingest a small Kubernetes documentation corpus.
- [ ] Verify indexed chunk counts.
- [ ] Verify dense retrieval.
- [ ] Verify sparse retrieval.
- [ ] Verify hybrid retrieval.
- [ ] Verify version filtering.
- [ ] Verify citations in chat.
- [ ] Verify re-ingestion.
- [ ] Verify document deletion.
- [ ] Test malicious instructions embedded in retrieved documents.
- [ ] Run backend tests.
- [ ] Run frontend build.
- [ ] Update project status and next-session handoff.

## Completion criteria

Milestone 3 is complete only when ingestion, retrieval, document management, chat integration, citations and frontend functionality work together and have appropriate test coverage.