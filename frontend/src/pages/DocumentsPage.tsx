import { useEffect, useState } from 'react'
import { Trash2, Upload, RefreshCw, FileText, AlertCircle, CheckCircle } from 'lucide-react'
import { ragService, type RagDocument } from '../services/ragService'

export function DocumentsPage() {
  const [documents, setDocuments] = useState<RagDocument[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [ingestPath, setIngestPath] = useState('')
  const [ingestVersion, setIngestVersion] = useState('')
  const [ingestRecursive, setIngestRecursive] = useState(true)
  const [ingesting, setIngesting] = useState(false)
  const [ingestResult, setIngestResult] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = async () => {
    setLoading(true)
    try {
      const data = await ragService.listDocuments()
      setDocuments(data.documents)
      setTotal(data.total)
    } catch (e) {
      setError('Failed to load documents')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const handleIngest = async () => {
    if (!ingestPath.trim()) return
    setIngesting(true)
    setIngestResult(null)
    try {
      const result = await ragService.ingest({
        source_path: ingestPath.trim(),
        version: ingestVersion.trim() || undefined,
        recursive: ingestRecursive,
      })
      setIngestResult(
        result.succeeded
          ? `✓ Ingested ${result.chunks_created} chunks from ${result.total_files} file(s)`
          : `✗ Ingestion failed: ${result.errors[0] || 'unknown error'}`
      )
      if (result.succeeded) {
        setIngestPath('')
        await load()
      }
    } catch (e: unknown) {
      setIngestResult(`✗ Error: ${e instanceof Error ? e.message : 'unknown'}`)
    } finally {
      setIngesting(false)
    }
  }

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`Delete "${name}" and all its vector embeddings?`)) return
    try {
      await ragService.deleteDocument(id)
      setDocuments(prev => prev.filter(d => d.id !== id))
      setTotal(prev => prev - 1)
    } catch (e) {
      setError('Failed to delete document')
    }
  }

  const docTypeColor = (type: string) => {
    const colors: Record<string, string> = {
      markdown: 'bg-blue-500/20 text-blue-400',
      yaml: 'bg-green-500/20 text-green-400',
      pdf: 'bg-red-500/20 text-red-400',
      html: 'bg-orange-500/20 text-orange-400',
      dockerfile: 'bg-purple-500/20 text-purple-400',
      text: 'bg-muted text-muted-foreground',
    }
    return colors[type] || 'bg-muted text-muted-foreground'
  }

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-border flex-shrink-0">
        <div>
          <h1 className="text-lg font-semibold text-foreground">Knowledge Base</h1>
          <p className="text-sm text-muted-foreground">{total} document{total !== 1 ? 's' : ''} ingested</p>
        </div>
        <button onClick={load} className="p-2 rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground transition-colors">
          <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-6 space-y-6">
        {/* Ingest form */}
        <div className="rounded-xl border border-border bg-card p-4 space-y-3">
          <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
            <Upload size={15} /> Ingest Documents
          </h2>
          <div className="space-y-2">
            <input
              type="text"
              value={ingestPath}
              onChange={e => setIngestPath(e.target.value)}
              placeholder="/home/praveen/projects/kube-assistant/knowledge/kubernetes"
              className="w-full px-3 py-2 rounded-lg border border-border bg-background text-sm
                         text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
            />
            <div className="flex gap-3 items-center">
              <input
                type="text"
                value={ingestVersion}
                onChange={e => setIngestVersion(e.target.value)}
                placeholder="Version (e.g. 1.32)"
                className="flex-1 px-3 py-2 rounded-lg border border-border bg-background text-sm
                           text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
              <label className="flex items-center gap-2 text-sm text-muted-foreground cursor-pointer">
                <input
                  type="checkbox"
                  checked={ingestRecursive}
                  onChange={e => setIngestRecursive(e.target.checked)}
                  className="rounded"
                />
                Recursive
              </label>
              <button
                onClick={handleIngest}
                disabled={ingesting || !ingestPath.trim()}
                className="px-4 py-2 rounded-lg bg-primary text-primary-foreground text-sm font-medium
                           hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {ingesting ? 'Ingesting…' : 'Ingest'}
              </button>
            </div>
          </div>
          {ingestResult && (
            <p className={`text-xs ${ingestResult.startsWith('✓') ? 'text-green-400' : 'text-destructive'}`}>
              {ingestResult}
            </p>
          )}
        </div>

        {/* Error */}
        {error && (
          <div className="flex items-center gap-2 text-sm text-destructive bg-destructive/10 rounded-lg px-3 py-2">
            <AlertCircle size={14} /> {error}
          </div>
        )}

        {/* Documents table */}
        {loading ? (
          <div className="text-center text-muted-foreground py-8 text-sm">Loading…</div>
        ) : documents.length === 0 ? (
          <div className="text-center py-12 space-y-2">
            <FileText size={32} className="mx-auto text-muted-foreground" />
            <p className="text-sm text-muted-foreground">No documents ingested yet.</p>
            <p className="text-xs text-muted-foreground">Use the form above to ingest Kubernetes documentation.</p>
          </div>
        ) : (
          <div className="rounded-xl border border-border overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-muted/50">
                  <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Document</th>
                  <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Type</th>
                  <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Version</th>
                  <th className="text-right px-4 py-2 text-xs font-medium text-muted-foreground">Chunks</th>
                  <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Status</th>
                  <th className="px-4 py-2" />
                </tr>
              </thead>
              <tbody>
                {documents.map((doc, i) => (
                  <tr key={doc.id} className={`border-b border-border last:border-0 hover:bg-muted/30 transition-colors ${i % 2 === 0 ? '' : 'bg-muted/10'}`}>
                    <td className="px-4 py-2">
                      <div className="font-medium text-foreground truncate max-w-xs" title={doc.source_path}>
                        {doc.document_name}
                      </div>
                      <div className="text-xs text-muted-foreground truncate max-w-xs" title={doc.source_path}>
                        {doc.source_path.replace('/home/praveen/projects/kube-assistant/', '…/')}
                      </div>
                    </td>
                    <td className="px-4 py-2">
                      <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${docTypeColor(doc.doc_type)}`}>
                        {doc.doc_type}
                      </span>
                    </td>
                    <td className="px-4 py-2 text-xs text-muted-foreground">{doc.version || '—'}</td>
                    <td className="px-4 py-2 text-right text-xs text-muted-foreground">{doc.chunk_count}</td>
                    <td className="px-4 py-2">
                      {doc.ingestion_status === 'complete'
                        ? <CheckCircle size={14} className="text-green-500" />
                        : <span className="text-xs text-yellow-500">{doc.ingestion_status}</span>}
                    </td>
                    <td className="px-4 py-2 text-right">
                      <button
                        onClick={() => handleDelete(doc.id, doc.document_name)}
                        className="p-1 rounded hover:bg-destructive/20 text-muted-foreground hover:text-destructive transition-colors"
                        title="Delete"
                      >
                        <Trash2 size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
