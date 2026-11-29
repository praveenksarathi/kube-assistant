import { useEffect, useState } from 'react'
import { apiFetch } from '../../services/api'

interface HealthResponse {
  status: string
  version: string
}

export function ConnectionIndicator() {
  const [connected, setConnected] = useState<boolean | null>(null)
  const [version, setVersion] = useState<string>('')

  useEffect(() => {
    const check = async () => {
      try {
        const data = await apiFetch<HealthResponse>('/api/health')
        setConnected(data.status === 'ok')
        setVersion(data.version)
      } catch {
        setConnected(false)
      }
    }
    check()
    const interval = setInterval(check, 30000)
    return () => clearInterval(interval)
  }, [])

  if (connected === null) return null

  return (
    <div className="flex items-center gap-2 px-3 py-1.5 rounded-md bg-muted text-xs">
      <div className={`w-2 h-2 rounded-full ${connected ? 'bg-green-500' : 'bg-red-500'}`} />
      <span className="text-muted-foreground">
        {connected ? `API v${version}` : 'Disconnected'}
      </span>
    </div>
  )
}
