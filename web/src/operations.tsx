import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

export type Host = {
  sampled_at?: number; cpu_percent?: number | null
  ram?: {available_bytes: number; total_bytes: number; percent: number} | null
  disk?: {used_bytes: number; free_bytes: number; total_bytes: number}
  gpu?: {name: string; percent: number | null; vram_used_mib: number | null; vram_total_mib: number | null}[] | null
  ollama?: {available: boolean; models: string[]}
  backup?: {path: string; last_snapshot: number | null; error: string | null}
}
type Worker = {stage: string; updated_at: number}
type Request = <T>(url: string, options?: RequestInit) => Promise<T>
type Hit = {resource_id: number; name: string; excerpt: string; citations: {source: string; path: string}[]}

export const bytes = (value: number) => new Intl.NumberFormat(undefined, {maximumFractionDigits: 1})
  .format(value / 1024 ** 3) + ' GiB'

export function System({host, workers}: {host: Host; workers: Record<string, Worker>}) {
  return <section className="panel workspace-panel">
    <h2>Workstation</h2>
    <dl className="facts">
      <dt>CPU utilization</dt><dd>{host.cpu_percent == null ? 'Unavailable' : host.cpu_percent + '%'}</dd>
      <dt>RAM utilization</dt><dd>{host.ram ? host.ram.percent + '% · ' + bytes(host.ram.available_bytes) + ' free' : 'Unavailable'}</dd>
      <dt>Disk</dt><dd>{host.disk ? bytes(host.disk.used_bytes) + ' used · ' + bytes(host.disk.free_bytes) + ' free' : 'Unavailable'}</dd>
      <dt>GPU and VRAM</dt><dd>{host.gpu?.length ? host.gpu.map(gpu => <div key={gpu.name}>
        {gpu.name} · {gpu.percent == null ? 'utilization unavailable' : gpu.percent + '%'}
        {' · '}{gpu.vram_used_mib ?? 'Unknown'} / {gpu.vram_total_mib ?? 'unknown'} MiB
      </div>) : 'Unavailable'}</dd>
      <dt>Ollama</dt><dd>{host.ollama ? host.ollama.available ? 'Available' : 'Unavailable' : 'Awaiting sample'}</dd>
      <dt>Last measurement</dt><dd>{host.sampled_at ? new Date(host.sampled_at * 1000).toLocaleTimeString() : 'Awaiting sample'}</dd>
      {Object.entries(workers).map(([name, worker]) => <div className="fact-row" key={name}>
        <dt>{name} worker</dt><dd>{worker.stage} · Last update {new Date(worker.updated_at * 1000).toLocaleTimeString()}</dd>
      </div>)}
    </dl>
  </section>
}

export function Recovery({host, request}: {host: Host; request: Request}) {
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  async function run(intent: 'integrity' | 'backup' | 'rebuild') {
    setBusy(true)
    try {
      const result = await request<{ok: boolean}>('/api/recovery/' + intent, {method: intent === 'integrity' ? 'GET' : 'POST'})
      setNotice(result.ok ? {integrity: 'SQLite integrity check passed.', backup: 'Backup written and verified.',
        rebuild: 'Keyword index rebuilt.'}[intent] : 'SQLite integrity check failed.')
    } catch (error) { setNotice(String(error)) }
    finally { setBusy(false) }
  }
  return <section className="panel workspace-panel">
    <h2>Backup and integrity</h2>
    <p>{host.backup?.last_snapshot ? 'Last snapshot ' + new Date(host.backup.last_snapshot * 1000).toLocaleString() : 'No snapshot measurement yet.'}</p>
    {host.backup?.path && <p>{host.backup.path}</p>}
    {host.backup?.error && <p role="alert">{host.backup.error}</p>}
    <div className="tabs">
      <button disabled={busy} onClick={() => void run('integrity')}>Check integrity</button>
      <button disabled={busy} onClick={() => void run('backup')}>Create verified backup</button>
      <button disabled={busy} onClick={() => void run('rebuild')}>Rebuild keyword index</button>
    </div>
    {notice && <p role="status">{notice}</p>}
    <p>Stop HIVE before running RESET-HIVE.cmd to archive or restore an installation.</p>
  </section>
}

export function Search({request, open}: {request: Request; open: (id: number) => void}) {
  const [results, setResults] = useState<Hit[]>([])
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const query = new URLSearchParams({q: String(values.get('q')), mode: String(values.get('mode'))})
    setBusy(true)
    try {
      const response = await request<{hits: Hit[]; semantic_error: string | null}>('/api/search?' + query)
      setResults(response.hits)
      setNotice(response.semantic_error ? 'Semantic retrieval unavailable. ' + response.semantic_error :
        response.hits.length ? '' : 'No matching resources.')
    } catch (error) { setNotice(String(error)) }
    finally { setBusy(false) }
  }
  return <section className="panel workspace-panel">
    <form className="filters" onSubmit={search}>
      <input required name="q" maxLength={1500} type="search" aria-label="Search knowledge" placeholder="Search your knowledge library" />
      <select name="mode" aria-label="Retrieval method"><option value="hybrid">Hybrid</option><option value="keyword">Keyword</option>
        <option value="semantic">Semantic</option></select>
      <button className="primary" disabled={busy}>Search</button>
    </form>
    {notice && <p role="status">{notice}</p>}
    {results.map(hit => <article key={hit.resource_id} className="search-result">
      <h3><button className="link" onClick={() => open(hit.resource_id)}>{hit.name}</button></h3>
      <p>{hit.excerpt}</p>
      {hit.citations.map(cite => <small key={cite.source + ':' + cite.path}>{cite.source} · {cite.path}</small>)}
    </article>)}
  </section>
}

export function Settings({request}: {request: Request}) {
  const [settings, setSettings] = useState<Record<string, unknown>>({})
  const [error, setError] = useState('')
  useEffect(() => { request<Record<string, unknown>>('/api/settings').then(setSettings).catch(error => setError(String(error))) }, [request])
  return <section className="panel workspace-panel">
    <h2>Active configuration</h2>
    {error && <p role="alert">{error}</p>}
    <dl className="facts">{Object.entries(settings).map(([key, value]) => <div className="fact-row" key={key}>
      <dt>{key.replaceAll('_', ' ')}</dt><dd>{typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd>
    </div>)}</dl>
    <p>Settings are configured with HIVE environment variables before startup.</p>
  </section>
}
