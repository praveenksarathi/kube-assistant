import { apiFetch, apiDelete } from './api'

export interface RagDocument {
  id: string
  source_path: string
  source_url: string | null
  document_name: string
  doc_type: string
  version: string | null
  ingestion_status: string
  chunk_count: number
  ingested_at: string | null
}

export interface IngestRequest {
  source_path?: string
  source_url?: string
  version?: string
  recursive?: boolean
}

export interface IngestionResult {
  total_files: number
  chunks_created: number
  chunks_skipped: number
  files_skipped: number
  errors: string[]
  succeeded: boolean
}

export const ragService = {
  async listDocuments(): Promise<{ documents: RagDocument[]; total: number }> {
    return apiFetch('/api/v1/rag/documents')
  },
  async ingest(request: IngestRequest): Promise<IngestionResult> {
    return apiFetch('/api/v1/rag/ingest', {
      method: 'POST',
      body: JSON.stringify(request),
    })
  },
  async deleteDocument(id: string): Promise<void> {
    return apiDelete(`/api/v1/rag/documents/${id}`)
  },
}
