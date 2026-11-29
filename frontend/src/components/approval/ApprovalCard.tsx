import { useState } from 'react'
import { CheckCircle, XCircle, ChevronDown, ChevronUp, Shield } from 'lucide-react'
import { ManifestViewer } from '../manifests/ManifestViewer'

interface ResourceItem {
  kind: string
  name: string
}

interface ManifestItem {
  kind: string
  name: string
  yaml: string
}

interface ValidationSummary {
  passed: boolean
  error_count: number
  warning_count: number
}

interface ApprovalData {
  deployment_id: string
  cluster_context: string
  namespace: string
  resources: ResourceItem[]
  combined_hash: string
  validation_summary: ValidationSummary
  manifests: ManifestItem[]
}

interface ApprovalCardProps {
  data: ApprovalData
  onDecision: (deploymentId: string, decision: 'approve' | 'reject') => Promise<void>
}

export function ApprovalCard({ data, onDecision }: ApprovalCardProps) {
  const [expanded, setExpanded] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [decided, setDecided] = useState<'approve' | 'reject' | null>(null)

  const handleDecision = async (decision: 'approve' | 'reject') => {
    if (submitting || decided) return
    setSubmitting(true)
    try {
      await onDecision(data.deployment_id, decision)
      setDecided(decision)
    } finally {
      setSubmitting(false)
    }
  }

  if (decided === 'reject') {
    return (
      <div className="rounded-xl border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive flex items-center gap-2">
        <XCircle size={16} />
        Deployment rejected — no changes were made to the cluster.
      </div>
    )
  }

  if (decided === 'approve') {
    return (
      <div className="rounded-xl border border-green-500/40 bg-green-500/10 px-4 py-3 text-sm text-green-400 flex items-center gap-2">
        <CheckCircle size={16} />
        Deployment approved — applying to cluster…
      </div>
    )
  }

  return (
    <div className="rounded-xl border border-primary/40 bg-card overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-2 px-4 py-3 bg-primary/10 border-b border-primary/20">
        <Shield size={16} className="text-primary" />
        <span className="text-sm font-semibold text-foreground">Approval Required</span>
      </div>

      {/* Summary */}
      <div className="px-4 py-3 space-y-2 text-sm">
        <div className="grid grid-cols-2 gap-2">
          <div>
            <span className="text-muted-foreground">Cluster</span>
            <p className="font-mono text-xs text-foreground mt-0.5">{data.cluster_context || 'kind-kube-assistant'}</p>
          </div>
          <div>
            <span className="text-muted-foreground">Namespace</span>
            <p className="font-mono text-xs text-foreground mt-0.5">{data.namespace}</p>
          </div>
        </div>

        {/* Resources */}
        <div>
          <span className="text-muted-foreground">Resources to create</span>
          <div className="flex flex-wrap gap-1 mt-1">
            {data.resources.map((r, i) => (
              <span key={i} className="text-xs bg-muted px-2 py-0.5 rounded font-mono">
                {r.kind}/{r.name}
              </span>
            ))}
          </div>
        </div>

        {/* Validation */}
        <div className="flex items-center gap-2">
          {data.validation_summary.passed ? (
            <span className="flex items-center gap-1 text-xs text-green-400">
              <CheckCircle size={12} /> Validation passed
            </span>
          ) : (
            <span className="flex items-center gap-1 text-xs text-destructive">
              <XCircle size={12} /> {data.validation_summary.error_count} validation error(s)
            </span>
          )}
          {data.validation_summary.warning_count > 0 && (
            <span className="text-xs text-yellow-500">
              {data.validation_summary.warning_count} warning(s)
            </span>
          )}
        </div>

        {/* Manifest toggle */}
        <button
          onClick={() => setExpanded(!expanded)}
          className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          {expanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          {expanded ? 'Hide' : 'Show'} manifests
        </button>

        {expanded && (
          <div className="space-y-2 mt-1">
            {data.manifests.map((m, i) => (
              <div key={i}>
                <p className="text-xs text-muted-foreground mb-1">{m.kind}/{m.name}</p>
                <ManifestViewer yaml={m.yaml} />
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Action buttons */}
      <div className="flex gap-2 px-4 py-3 border-t border-border">
        <button
          onClick={() => handleDecision('approve')}
          disabled={submitting}
          className="flex-1 flex items-center justify-center gap-2 py-2 rounded-lg
                     bg-green-600 hover:bg-green-500 text-white text-sm font-medium
                     transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <CheckCircle size={15} />
          Approve
        </button>
        <button
          onClick={() => handleDecision('reject')}
          disabled={submitting}
          className="flex-1 flex items-center justify-center gap-2 py-2 rounded-lg
                     bg-destructive/80 hover:bg-destructive text-white text-sm font-medium
                     transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
        >
          <XCircle size={15} />
          Reject
        </button>
      </div>
    </div>
  )
}
