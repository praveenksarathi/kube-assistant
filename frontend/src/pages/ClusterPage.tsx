import { useEffect, useState } from 'react'
import { RefreshCw, AlertCircle, CheckCircle, XCircle, Clock, Server } from 'lucide-react'
import { kubernetesService, type Pod, type Deployment, type KubeEvent } from '../services/kubernetesService'

const PERMITTED_NAMESPACES = ['dev', 'staging']

function StatusBadge({ phase, reason }: { phase: string; reason?: string }) {
  const text = reason || phase
  const color =
    text === 'Running' ? 'bg-green-500/20 text-green-400' :
    ['CrashLoopBackOff', 'Error', 'OOMKilled', 'Failed'].includes(text) ? 'bg-red-500/20 text-destructive' :
    ['Pending', 'ContainerCreating', 'ImagePullBackOff', 'ErrImagePull'].includes(text) ? 'bg-yellow-500/20 text-yellow-400' :
    'bg-muted text-muted-foreground'
  return <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${color}`}>{text}</span>
}

export function ClusterPage() {
  const [namespace, setNamespace] = useState('dev')
  const [pods, setPods] = useState<Pod[]>([])
  const [deployments, setDeployments] = useState<Deployment[]>([])
  const [events, setEvents] = useState<KubeEvent[]>([])
  const [clusterVersion, setClusterVersion] = useState<string | null>(null)
  const [connected, setConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [logPod, setLogPod] = useState<string | null>(null)
  const [logs, setLogs] = useState('')
  const [logsLoading, setLogsLoading] = useState(false)

  const load = async () => {
    setLoading(true)
    try {
      const health = await kubernetesService.getHealth()
      setConnected(health.connected)
      setClusterVersion(health.version)
      if (!health.connected) return

      const [podsData, deploymentsData, eventsData] = await Promise.all([
        kubernetesService.getPods(namespace),
        kubernetesService.getDeployments(namespace),
        kubernetesService.getEvents(namespace),
      ])
      setPods(podsData.pods)
      setDeployments(deploymentsData.deployments)
      setEvents(eventsData.events.slice(0, 20))
    } catch (e) {
      console.error('Cluster load error', e)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [namespace])

  const viewLogs = async (podName: string) => {
    setLogPod(podName)
    setLogsLoading(true)
    try {
      const data = await kubernetesService.getPodLogs(namespace, podName)
      setLogs(data.logs)
    } catch (e) {
      setLogs('Failed to retrieve logs')
    } finally {
      setLogsLoading(false)
    }
  }

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-border flex-shrink-0">
        <div className="flex items-center gap-3">
          <div className={`w-2.5 h-2.5 rounded-full ${connected ? 'bg-green-500' : 'bg-red-500'}`} />
          <div>
            <h1 className="text-lg font-semibold text-foreground">Cluster Dashboard</h1>
            <p className="text-xs text-muted-foreground">
              {connected ? `Kubernetes ${clusterVersion || ''}` : 'Cluster unreachable'}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={namespace}
            onChange={e => setNamespace(e.target.value)}
            className="px-3 py-1.5 rounded-lg border border-border bg-background text-sm text-foreground
                       focus:outline-none focus:ring-1 focus:ring-primary"
          >
            {PERMITTED_NAMESPACES.map(ns => (
              <option key={ns} value={ns}>{ns}</option>
            ))}
          </select>
          <button onClick={load} className="p-2 rounded-lg hover:bg-muted text-muted-foreground hover:text-foreground transition-colors">
            <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {!connected ? (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-center space-y-2">
            <Server size={32} className="mx-auto text-muted-foreground" />
            <p className="text-sm text-muted-foreground">Cluster not reachable</p>
            <p className="text-xs text-muted-foreground">Run scripts/setup-kind.sh to create the kind cluster</p>
          </div>
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Deployments */}
          <section>
            <h2 className="text-sm font-semibold text-foreground mb-3">
              Deployments <span className="text-muted-foreground font-normal">({deployments.length})</span>
            </h2>
            {deployments.length === 0 ? (
              <p className="text-xs text-muted-foreground">No deployments in {namespace}</p>
            ) : (
              <div className="rounded-xl border border-border overflow-hidden">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border bg-muted/50">
                      <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Name</th>
                      <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Replicas</th>
                      <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Image</th>
                      <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Age</th>
                    </tr>
                  </thead>
                  <tbody>
                    {deployments.map(d => (
                      <tr key={d.name} className="border-b border-border last:border-0 hover:bg-muted/30">
                        <td className="px-4 py-2 font-medium text-foreground">{d.name}</td>
                        <td className="px-4 py-2">
                          <span className={`text-xs font-mono ${d.ready_replicas >= d.desired_replicas ? 'text-green-400' : 'text-yellow-400'}`}>
                            {d.ready_replicas}/{d.desired_replicas}
                          </span>
                        </td>
                        <td className="px-4 py-2 text-xs text-muted-foreground font-mono truncate max-w-xs">
                          {d.images[0] || '—'}
                        </td>
                        <td className="px-4 py-2 text-xs text-muted-foreground">{d.age}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Pods */}
          <section>
            <h2 className="text-sm font-semibold text-foreground mb-3">
              Pods <span className="text-muted-foreground font-normal">({pods.length})</span>
            </h2>
            {pods.length === 0 ? (
              <p className="text-xs text-muted-foreground">No pods in {namespace}</p>
            ) : (
              <div className="rounded-xl border border-border overflow-hidden">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-border bg-muted/50">
                      <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Name</th>
                      <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Status</th>
                      <th className="text-right px-4 py-2 text-xs font-medium text-muted-foreground">Restarts</th>
                      <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Node</th>
                      <th className="text-left px-4 py-2 text-xs font-medium text-muted-foreground">Age</th>
                      <th className="px-4 py-2" />
                    </tr>
                  </thead>
                  <tbody>
                    {pods.map(p => (
                      <tr key={p.name} className="border-b border-border last:border-0 hover:bg-muted/30">
                        <td className="px-4 py-2 font-mono text-xs text-foreground">{p.name}</td>
                        <td className="px-4 py-2"><StatusBadge phase={p.phase} reason={p.reason} /></td>
                        <td className="px-4 py-2 text-right text-xs text-muted-foreground">{p.restart_count}</td>
                        <td className="px-4 py-2 text-xs text-muted-foreground truncate max-w-xs">{p.node}</td>
                        <td className="px-4 py-2 text-xs text-muted-foreground">{p.age}</td>
                        <td className="px-4 py-2 text-right">
                          <button
                            onClick={() => viewLogs(p.name)}
                            className="text-xs text-primary hover:underline"
                          >
                            Logs
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Events */}
          {events.length > 0 && (
            <section>
              <h2 className="text-sm font-semibold text-foreground mb-3">Recent Events</h2>
              <div className="rounded-xl border border-border overflow-hidden">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-border bg-muted/50">
                      <th className="text-left px-4 py-2 font-medium text-muted-foreground">Type</th>
                      <th className="text-left px-4 py-2 font-medium text-muted-foreground">Reason</th>
                      <th className="text-left px-4 py-2 font-medium text-muted-foreground">Object</th>
                      <th className="text-left px-4 py-2 font-medium text-muted-foreground">Message</th>
                      <th className="text-right px-4 py-2 font-medium text-muted-foreground">Age</th>
                    </tr>
                  </thead>
                  <tbody>
                    {events.map((e, i) => (
                      <tr key={i} className="border-b border-border last:border-0 hover:bg-muted/30">
                        <td className="px-4 py-2">
                          <span className={e.type === 'Warning' ? 'text-yellow-400' : 'text-muted-foreground'}>
                            {e.type}
                          </span>
                        </td>
                        <td className="px-4 py-2 text-foreground">{e.reason}</td>
                        <td className="px-4 py-2 text-muted-foreground font-mono">{e.object}</td>
                        <td className="px-4 py-2 text-muted-foreground max-w-sm truncate" title={e.message}>{e.message}</td>
                        <td className="px-4 py-2 text-right text-muted-foreground">{e.age}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      )}

      {/* Log drawer */}
      {logPod && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-end" onClick={() => setLogPod(null)}>
          <div className="w-full bg-card border-t border-border rounded-t-xl max-h-[70vh] flex flex-col"
               onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between px-4 py-3 border-b border-border">
              <span className="text-sm font-medium text-foreground font-mono">{logPod}</span>
              <button onClick={() => setLogPod(null)} className="text-muted-foreground hover:text-foreground text-xs">Close</button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 bg-black/40">
              {logsLoading ? (
                <p className="text-muted-foreground text-xs">Loading logs…</p>
              ) : (
                <pre className="text-xs text-green-400 font-mono whitespace-pre-wrap">{logs}</pre>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
