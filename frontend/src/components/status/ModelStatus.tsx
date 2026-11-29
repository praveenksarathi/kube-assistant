import { useEffect, useState } from 'react'
import { apiFetch } from '../../services/api'

interface ModelStatusResponse {
  configured_model: string
  loaded_model: string | null
  vram_free_mb: number | null
  gpu_available: boolean
  vram_warning: string | null
}

export function ModelStatus() {
  const [status, setStatus] = useState<ModelStatusResponse | null>(null)

  useEffect(() => {
    const load = async () => {
      try {
        const data = await apiFetch<ModelStatusResponse>('/api/v1/models/status')
        setStatus(data)
      } catch {
        // silent — not critical for UI
      }
    }
    load()
    const interval = setInterval(load, 60000)
    return () => clearInterval(interval)
  }, [])

  if (!status) return null

  return (
    <div className="px-3 py-2 space-y-1">
      <div className="text-xs font-medium text-muted-foreground uppercase tracking-wide">Model</div>
      <div className="text-xs text-foreground font-mono truncate" title={status.configured_model}>
        {status.configured_model}
      </div>
      {status.gpu_available && status.vram_free_mb !== null && (
        <div className="text-xs text-muted-foreground">
          {Math.round(status.vram_free_mb / 1024 * 10) / 10} GB VRAM free
        </div>
      )}
      {status.vram_warning && (
        <div className="text-xs text-yellow-500">⚠ {status.vram_warning}</div>
      )}
    </div>
  )
}
