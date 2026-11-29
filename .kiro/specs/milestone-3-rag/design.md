# Milestone 3 — RAG Design

## 1. Architecture overview

The RAG pipeline extends the existing implementation rather than replacing it.

```text
Knowledge directory
       |
       v
Document discovery
       |
       v
File filtering
       |
       v
Document loaders
       |
       v
Sanitisation
       |
       v
Chunking
       |
       v
Metadata generation
       |
       +----------------------+
       |                      |
       v                      v
Dense embeddings         BM25 sparse vectors
       |                      |
       +-----------+----------+
                   |
                   v
             Qdrant upsert
                   |
                   v
             Hybrid retrieval
                   |
                   v
              RRF fusion
                   |
                   v
            Retrieved context
                   |
                   v
              Chat prompt
                   |
                   v
             LLM streaming
                   |
                   v
            Answer + citations
```

## 2. Ingestion pipeline

Proposed module:

`backend/app/rag/ingestion/pipeline.py`

Responsibilities:

- Discover eligible documents.
- Filter excluded files.
- Load document contents.
- Sanitise content.
- Split documents into chunks.
- Generate metadata.
- Generate dense embeddings.
- Generate sparse BM25 vectors.
- Construct Qdrant points.
- Upsert points in batches.
- Return an ingestion summary.

Reuse the existing loaders, sanitiser, splitters, metadata builder, embeddings and Qdrant wrapper.

Do not duplicate their functionality.

## 3. Document identity

Define deterministic document IDs based on canonical relative source paths or a persisted mapping.

Define deterministic chunk IDs based on document identity, chunk index and content hash.

Re-ingestion must not create duplicate chunks.

For changed documents, prepare and validate replacement chunks before deleting stale indexed chunks.

The existing `delete_by_source_path()` returns a placeholder count of 1. Do not use that return value as an actual deleted-point count.

## 4. Sparse vectors

The Qdrant collection already defines the named sparse vector `sparse`.

Use a BM25 encoder compatible with the installed FastEmbed version.

Before implementing:
- Check the installed package version.
- Verify the actual encoder API.
- Confirm returned indices and values.
- Confirm compatibility with Qdrant sparse vector models.

Do not assume method signatures.

Initialise the encoder once where practical.

## 5. Retrieval modules

Create the following modules:

`backend/app/rag/retrieval/semantic.py`

Responsibilities:
- Embed the query.
- Call `search_dense()`.
- Return scored payloads.

`backend/app/rag/retrieval/keyword.py`

Responsibilities:
- Encode the query using BM25.
- Call `search_sparse()`.
- Return scored payloads.

`backend/app/rag/retrieval/fusion.py`

Responsibilities:
- Implement Reciprocal Rank Fusion.
- Deduplicate results.
- Preserve source metadata.
- Produce deterministic ordering.

Suggested RRF formula:

`RRF_score(document) = sum(1 / (k + rank))`

Use a documented constant, such as 60.

Do not directly add raw dense and sparse scores because their score scales differ.

`backend/app/rag/retrieval/retriever.py`

Responsibilities:
- Coordinate semantic and keyword retrieval.
- Apply version filters.
- Fuse results.
- Return the configured final top-k results.

## 6. Document service

Proposed module:

`backend/app/rag/documents.py`

Responsibilities:
- List indexed documents.
- Group chunk payloads by document.
- Delete all chunks for one document.
- Return accurate status information.

Use stable document IDs rather than accepting arbitrary filesystem paths from users.

## 7. API

Proposed modules:

- `backend/app/api/routes/rag.py`
- `backend/app/schemas/rag.py`

Endpoints:

- `POST /api/v1/rag/ingest`
- `GET /api/v1/rag/documents`
- `DELETE /api/v1/rag/documents/{document_id}`
- Optional `POST /api/v1/rag/query`

Mount the router in `main.py`.

Restrict ingestion to the configured knowledge directory.

## 8. Application startup

The existing `main.py` lifespan initialises the database and runs migrations.

Qdrant initialisation is not currently called in the observed lifespan implementation.

Add Qdrant initialisation with a deliberate failure policy.

Two acceptable approaches:

- Fail application startup if RAG is mandatory.
- Continue in degraded mode if RAG is optional, while reporting its unavailable status through health diagnostics.

Choose one and test it.

## 9. Chat integration

The existing chat implementation is in:

`backend/app/api/routes/chat.py`

The existing prompt helpers are:

- `build_chat_messages()`
- `format_retrieved_documents()`

Integration sequence:

1. Receive the user message.
2. Retrieve relevant documents.
3. Format retrieved context.
4. Build the chat messages.
5. Stream the LLM response.
6. Include citations in the completion event.

Preserve the current SSE protocol and conversation persistence.

Citations must be generated only from retrieved payloads.

Define and test behaviour when retrieval fails.

## 10. Frontend

Extend the existing frontend services and types.

Existing files:
- `frontend/src/services/api.ts`
- `frontend/src/services/chatService.ts`
- `frontend/src/types/chat.ts`

Add:
- RAG API service functions.
- RAG TypeScript types.
- Document management UI.
- Source citation component.
- Citation rendering in chat messages.

Do not create a second API client.

## 11. Testing

Create tests under `backend/tests/`.

Suggested test areas:

- Loaders.
- Sanitisation.
- Chunking.
- Metadata.
- Ingestion pipeline.
- Dense retrieval.
- Sparse retrieval.
- RRF fusion.
- Document service.
- RAG API.
- Chat integration and SSE citations.

Mock Ollama and Qdrant in unit tests.

Use a disposable Qdrant instance for integration tests when available.

## 12. Open design decisions

Resolve these before implementation:

1. Exact FastEmbed BM25 API.
2. Stable document and point ID strategy.
3. How document inventory is stored.
4. Safe replacement semantics during re-ingestion.
5. Whether Qdrant failure blocks startup.
6. Exact SSE citation payload.
7. Whether ingestion is synchronous or background-based.

Avoid prematurely implementing the agent workflow in this milestone.