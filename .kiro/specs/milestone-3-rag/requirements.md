# Milestone 3 — RAG Pipeline Requirements

**Status:** Partially implemented.

## Objective

Complete the local Retrieval-Augmented Generation pipeline so Kube Assistant can ingest Kubernetes documentation, perform hybrid retrieval and use retrieved information to ground chat responses.

## R1 — Qdrant initialisation

1. Initialise the Qdrant collection during application startup.
2. Reuse `ensure_collection_exists()`.
3. Preserve the existing named dense and sparse vector configuration.
4. Create required payload indexes.
5. Handle Qdrant unavailability with a deliberate startup or degraded-mode policy.
6. Reflect Qdrant readiness in health diagnostics.

## R2 — Document ingestion

1. Ingest documents from the configured knowledge directory.
2. Reuse existing document loaders.
3. Support Markdown, text, PDF, HTML, YAML and Dockerfile.
4. Skip excluded files using `should_skip_file()`.
5. Handle unreadable and unsupported files gracefully.
6. Report ingestion outcomes per document.

The API must not permit arbitrary filesystem paths supplied by clients.

## R3 — Sanitisation

1. Apply existing sanitisation before embedding.
2. Detect sensitive content.
3. Never execute content found in documents.
4. Treat all document text as untrusted input.
5. Preserve the existing `SensitiveContentError` security behaviour.

## R4 — Chunking and metadata

1. Reuse `split_document()`.
2. Preserve chunk order and section information.
3. Reuse `build_chunk_payload()`.
4. Store document ID, source path, document name, document type, section, version, content hash, ingestion timestamp, chunk index and content.
5. Implement deterministic point IDs.
6. Make ingestion idempotent.

## R5 — Embeddings and sparse indexing

1. Reuse `embed_batch()` and `embed_text()`.
2. Validate dense vector dimensions.
3. Generate BM25 sparse vectors compatible with the existing Qdrant collection.
4. Keep embedding generation sequential by default.
5. Use bounded upsert batches.
6. Verify the installed FastEmbed API before implementation.

## R6 — Hybrid retrieval

1. Implement semantic retrieval using dense vectors.
2. Implement keyword retrieval using sparse vectors.
3. Combine rankings using Reciprocal Rank Fusion.
4. Deduplicate retrieved chunks.
5. Support Kubernetes version filtering.
6. Respect `rag_top_k_final`.
7. Preserve citation metadata.

## R7 — Document management

1. List indexed documents.
2. Delete documents by stable document ID.
3. Ensure deletion removes every chunk belonging to that document.
4. Prevent deletion of unrelated documents.
5. Report accurate operation results.

## R8 — RAG API

Create a RAG router under `/api/v1`.

Proposed endpoints:

- `POST /api/v1/rag/ingest`
- `GET /api/v1/rag/documents`
- `DELETE /api/v1/rag/documents/{document_id}`
- `POST /api/v1/rag/query` (optional diagnostic endpoint)

Create Pydantic schemas in `backend/app/schemas/rag.py`.

Mount the router in `backend/app/main.py`.

## R9 — Chat integration

1. Integrate retrieval into the existing chat request path.
2. Reuse `format_retrieved_documents()`.
3. Reuse `build_chat_messages()`.
4. Preserve the existing SSE streaming protocol.
5. Include citation metadata in the final completion event.
6. Never fabricate citations.
7. Define behaviour when Qdrant or retrieval is unavailable.
8. Preserve conversation persistence and database session handling.

## R10 — Frontend

1. Add a document management interface.
2. Allow users to trigger ingestion.
3. Display indexed documents.
4. Allow document deletion.
5. Display citations alongside assistant responses.
6. Display source name, section and version when available.
7. Preserve existing chat behaviour.

## Non-functional requirements

- All inference and vector storage remain local.
- No arbitrary filesystem access through the API.
- No secrets in logs.
- Use async I/O for network and database operations.
- Add unit and integration tests.
- Preserve the existing security instructions in the system prompt.

## Acceptance criteria

Milestone 3 is complete when:

- Qdrant initialises successfully.
- A representative Kubernetes documentation corpus can be ingested.
- Re-ingestion does not create uncontrolled duplicates.
- Dense retrieval works.
- Sparse retrieval works.
- Hybrid fusion works.
- Version filtering works.
- Chat answers can use retrieved context.
- Citations correspond to actual retrieved documents.
- Document deletion removes all associated chunks.
- Frontend document management works.
- Tests cover normal and failure scenarios.