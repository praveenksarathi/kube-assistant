import { useEffect, useState } from 'react'
import { RefreshCw, ChevronDown, ChevronUp, CheckCircle, XCircle, Clock } from 'lucide-react'
import { getDeploymentHistory } from '../services/deploymentService'
import { apiFetch } from '../services/api'

interface DeploymentItem {
  id: string
  conversation_id: string | null
  cluster_context: string
  namespace: string
  combined_manifest_hash: string
  approval_status: string
  approved_at: string | null
  executed_at: string | null
  deployment_status: string | null
  created_at: string
}

interface DeploymentDetail {
  id: string
  manifest_json: string
  execution_result_json: string | null
  deployment_status: string | null
  approval_status: string
}

function StatusBadge({ status }: { status: string }) {
  const styles: Record<string, string> = {
    succeeded: 'bg-green-500/20 text-green-400',
    consumed: 'bg-green-500/20 text-green-400',
    failed: 'bg-red-500/20 text-destructive',
    rejected: 'bg-red-500/20 text-destructive',
    pending: 'bg-yellow-500/20 text-yellow-400',
    approved: 'bg-blue-500/20 text-blue-400',
    expired: 'bg-muted text-muted-foreground',
  }
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${styles[status] || 'bg-muted text-muted-foreground'}`}>
      {status}
    </span>
  )
}

export function DeploymentHistoryPage() {
  const [deployments, setDeployments] = useState<DeploymentItem[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [expanded, setExpanded] = useState<string | null>(null)
  const [detail, setDetail] = useState<DeploymentDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const data = await getDeploymentHistory()
      setDeployments((data as any).deployments || [])
      setTotal((data as any).total || 0)
    } catch (e) {
      console.error('Failed to load deployments', e)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const toggleExpand = async (id: string) => {
    if (expanded === id) {
      setExpanded(null)
      setDetail(null)
      return
    }
    setExpanded(id)
    setDetailLoading(true)
    try {
      const d = await apiFetch<DeploymentDetail>(`/api/v1/deployments/${id}`)
      setDetail(d)
    } catch {
      setDetail(null)
    } finally {
      setDetailLoading(false)
    }
  }

  const formatDate = (iso: string | null) => {
    if (!iso) return '—'
    return new Date(iso).toLocaleString()
  }

  return (
    <div className="flex flex-col h-full overflow-hidden">
      <div className="flex items-center justify-between px-6 py-4 border-b border-border flex-shrink-0">
        <div>
          <h1 className="text-lg font-semibold text-foreground">Deployment History</h1>
          <p className="text-sm text-muted-foreground">{total} deployment{total !== 1 ? 's' : ''} recorded</p>
        </div>
        <button onClick={load} className="p-2 rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground transition-colors">
          <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        {loading ? (
          <div className="text-center text-muted-foreground py-8 text-sm">Loading…</div>
        ) : deployments.length === 0 ? (
          <div className="text-center py-12 space-y-2">
            <Clock size={32} className="mx-auto text-muted-foreground" />
            <p className="text-sm text-muted-foreground">No deployments yet.</p>
            <p className="text-xs text-muted-foreground">Deployments will appear here after you approve them in the chat.</p>
          </div>
        ) : (
          <div className="space-y-2">
            {deployments.map(d => (
              <div key={d.id} className="rounded-xl border border-border bg-card overflow-hidden">
                <button
                  className="w-full flex items-center gap-3 px-4 py-3 hover:bg-muted/30 transition-colors text-left"
                  onClick={() => toggleExpand(d.id)}
                >
                  <div className="flex-1 grid grid-cols-5 gap-4 items-center min-w-0">
                    <div>
                      <div className="text-xs font-mono text-muted-foreground">{d.id.slice(0, 8)}…</div>
                      <div className="text-xs text-muted-foreground">{formatDate(d.created_at)}</div>
                    </div>
                    <div className="text-xs">
                      <span className="text-muted-foreground">ns: </span>
                      <span className="font-medium text-foreground">{d.namespace}</span>
                    </div>
                    <div>
                      <StatusBadge status={d.deployment_status || d.approval_status} />
                    </div>
                    <div className="text-xs text-muted-foreground truncate font-mono">
                      {d.combined_manifest_hash.slice(0, 12)}…
                    </div>
                    <div className="text-xs text-muted-foreground">
                      {d.executed_at ? formatDate(d.executed_at) : 'not executed'}
                    </div>
                  </div>
                  {expanded === d.id ? <ChevronUp size={14} className="text-muted-foreground flex-shrink-0" /> : <ChevronDown size={14} className="text-muted-foreground flex-shrink-0" />}
                </button>

                {expanded === d.id && (
                  <div className="border-t border-border px-4 py-3 bg-black/20 space-y-3">
                    {detailLoading ? (
                      <p className="text-xs text-muted-foreground">Loading detail…</p>
                    ) : detail ? (
                      <>
                        {detail.execution_result_json && (() => {
                          try {
                            const result = JSON.parse(detail.execution_result_json)
                            return (
                              <div className="space-y-1">
                                <p className="text-xs font-medium text-foreground">Execution Result</p>
                                {result.operations_performed?.map((op: string, i: number) => (
                                  <div key={i} className="flex items-center gap-1 text-xs text-green-400">
                                    <CheckCircle size={11} /> {op}
                                  </div>
                                ))}
                                {result.errors?.map((err: string, i: number) => (
                                  <div key={i} className="flex items-center gap-1 text-xs text-destructive">
                                    <XCircle size={11} /> {err}
                                  </div>
                                ))}
                              </div>
                            )
                          } catch { return null }
                        })()}
                        <div>
                          <p className="text-xs font-medium text-foreground mb-1">Manifests</p>
                          {(() => {
                            try {
                              const manifests = JSON.parse(detail.manifest_json)
                              return manifests.map((m: any, i: number) => (
                                <div key={i} className="text-xs text-muted-foreground font-mono">
                                  {m.resource_kind}/{m.resource_name}
                                </div>
                              ))
                            } catch { return <p className="text-xs text-muted-foreground">Could not parse manifests</p> }
                          })()}
                        </div>
                      </>
                    ) : (
                      <p className="text-xs text-muted-foreground">Could not load detail</p>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
