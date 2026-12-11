import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

type Collector = {kind: string; name: string; available: boolean; mode: string; script?: string; catalog?: string[]}
type Source = {id: number; location: string; kind: string; watched: number; interval_seconds: number}
type Directory = {path: string; parent: string; directories: {name: string; path: string}[]}
export type Scan = {
  id: number; status: string; location: string; kind: string; elapsed: number; error?: string
  discovered: number | null; processed: number; accepted: number; duplicates: number
  failed: number; pending_intake: number; bytes: number
}
type ScanDetail = {
  logs: {id: number; message: string; item_key?: string; created: string}[]
  errors: {path: string; detail: string}[]
  resources: {id: number; resource_id?: number; name: string; status: string; processing_status?: string}[]
}
type Request = <T>(url: string, options?: RequestInit) => Promise<T>

const actions: Record<string, string[]> = {
  queued: ['pause', 'cancel'], scanning: ['pause', 'cancel'], paused: ['resume', 'cancel'], failed: ['retry'],
}

export function CollectionCenter({scans, request, refresh}: {scans: Scan[]; request: Request; refresh: () => Promise<void>}) {
  const [collectors, setCollectors] = useState<Collector[]>([])
  const [sources, setSources] = useState<Source[]>([])
  const [kind, setKind] = useState('folder')
  const [paths, setPaths] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState<ScanDetail>()
  const [selected, setSelected] = useState<number>()
  const [directory, setDirectory] = useState<Directory>()
  const revision = scans.find(scan => scan.id === selected)
  const localDirectory = kind === 'folder' || kind === 'git' || collectors.some(item => item.kind === kind && item.mode === 'existing output')
  const catalog = collectors.find(item => item.kind === kind)?.catalog ?? []
  useEffect(() => {
    Promise.all([request<Collector[]>('/api/collectors'), request<Source[]>('/api/sources')])
      .then(([catalog, sources]) => { setCollectors(catalog); setSources(sources) })
      .catch(error => setNotice(String(error)))
  }, [request])
  useEffect(() => {
    if (!selected) return
    const controller = new AbortController()
    request<ScanDetail>('/api/scans/' + selected, {signal: controller.signal})
      .then(setDetail).catch(error => { if (error.name !== 'AbortError') setNotice(String(error)) })
    return () => controller.abort()
  }, [selected, request, revision?.processed, revision?.status, revision?.pending_intake])

  async function start(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const items = paths.split(/\r?\n/).map(path => path.trim()).filter(Boolean)
    const interval_seconds = Number(data.get('interval'))
    setBusy(true)
    try {
      const result = await request<{location: string; scan_id?: number; error?: string}[]>('/api/sources', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(items.map(location => ({location, kind, interval_seconds}))),
      })
      setNotice(result.map(item => item.location + ' · ' + (item.error || 'Queued as #' + item.scan_id)).join('\n'))
      setSources(await request<Source[]>('/api/sources'))
      await refresh()
    } catch (error) { setNotice(String(error)) }
    finally { setBusy(false) }
  }

  async function control(id: number, action: string) {
    setBusy(true)
    try {
      await request('/api/scans/' + id + '/' + action, {method: 'POST'})
      await refresh()
    } catch (error) { setNotice(String(error)) }
    finally { setBusy(false) }
  }

  async function configure(source: Source, action: 'run' | 'disable') {
    setBusy(true)
    try {
      await request('/api/sources/' + source.id + '/' + action, {method: 'POST'})
      setSources(await request<Source[]>('/api/sources'))
      await refresh()
    } catch (error) { setNotice(String(error)) }
    finally { setBusy(false) }
  }

  async function browse(path = '') {
    try { setDirectory(await request<Directory>('/api/collection/directories?' + new URLSearchParams({path}))) }
    catch (error) { setNotice(String(error)) }
  }

  return <div className="collection">
    <section className="panel">
      <h2>Start collection</h2>
      <form onSubmit={start}>
        <label>Collector<select value={kind} onChange={event => setKind(event.target.value)}>
          {collectors.filter(item => item.available).map(item => <option key={item.kind} value={item.kind}>{item.name}</option>)}
        </select></label>
        <label>{localDirectory ? 'Absolute local paths' : kind.startsWith('xs-') ? 'Catalog labels, URLs, or all' : 'Public URLs'}
          <textarea rows={4} required value={paths} onChange={event => setPaths(event.target.value)}
            placeholder="One source per line" />
        </label>
        {!!catalog.length && <label>Add a catalog entry
          <select value="" onChange={event => {
            const entry = event.target.value
            if (entry) setPaths(current => current ? current.trimEnd() + '\n' + entry : entry)
          }}>
            <option value="">Select an entry</option>
            <option value="all">Entire catalog</option>
            {catalog.map(entry => <option key={entry}>{entry}</option>)}
          </select>
        </label>}
        {localDirectory && <div>
          <button type="button" onClick={() => void browse()}>Browse local directories</button>
          {directory && <div>
            <p>{directory.path}</p>
            <button type="button" disabled={directory.path === directory.parent} onClick={() => void browse(directory.parent)}>Parent</button>
            <button type="button" onClick={() => { setPaths(current => current ? current.trimEnd() + '\n' + directory.path : directory.path); setDirectory(undefined) }}>Add this directory</button>
            <ul>{directory.directories.map(item => <li key={item.path}>
              <button type="button" className="link" onClick={() => void browse(item.path)}>{item.name}</button>
            </li>)}</ul>
          </div>}
        </div>}
        <label>Repeat interval in seconds<input type="number" name="interval" min={0} max={2592000} defaultValue={0}/>
          <small>Use 0 for a single run. Recurring jobs require at least 60 seconds.</small>
        </label>
        <button className="primary" disabled={busy}>Start collection</button>
      </form>
      {notice && <p className="notice" role="status">{notice}</p>}
    </section>
    <section className="panel">
      <h2>Collection history</h2>
      <div className="table-wrap"><table>
        <thead><tr><th>Source</th><th>Status</th><th>Resources</th><th>Transfer</th><th>Controls</th></tr></thead>
        <tbody>{scans.map(scan => <tr key={scan.id}>
          <td><button className="link" onClick={() => { setDetail(undefined); setSelected(scan.id) }}>#{scan.id} {scan.location}</button></td>
          <td>{scan.status}{scan.error && <small>{scan.error}</small>}
            {scan.discovered === null ? scan.status === 'scanning' && <progress aria-label="Discovery in progress" /> :
              scan.discovered > 0 && <progress aria-label="Completed collection items" value={scan.processed} max={scan.discovered} />}
          </td>
          <td>{scan.processed} processed · {scan.accepted} queued · {scan.duplicates} duplicates · {scan.pending_intake} awaiting intake · {scan.failed} failed</td>
          <td>{scan.bytes.toLocaleString()} B{scan.elapsed > 0 && <small>{Math.round(scan.bytes / scan.elapsed).toLocaleString()} B/s average · {Math.round(scan.elapsed)} s elapsed</small>}
            {scan.discovered !== null && <small>{Math.max(0, scan.discovered - scan.processed)} files remaining
              {scan.status === 'scanning' && scan.processed > 0 && scan.discovered > scan.processed &&
                ' · About ' + Math.ceil((scan.discovered - scan.processed) * scan.elapsed / scan.processed) + ' s remaining'}
            </small>}
          </td>
          <td>{actions[scan.status]?.map(action => <button key={action} disabled={busy}
            onClick={() => void control(scan.id, action)}>{action}</button>)}</td>
        </tr>)}</tbody>
      </table></div>
      {!scans.length && <p>No collection runs yet.</p>}
    </section>
    {selected !== undefined && <section className="panel">
      <div className="dialog-header"><h2>Collection #{selected}</h2>
        <a href={'/api/scans/' + selected + '/report'} download>Download report</a>
        <button onClick={() => setSelected(undefined)}>Close</button></div>
      {detail ? <>
        <h3>Failures</h3>
        {detail.errors.length ? <ul>{detail.errors.map(error => <li key={error.path}>{error.path} · {error.detail}</li>)}</ul> : <p>No item failures.</p>}
        <h3>Intake receipts</h3>
        <ul>{detail.resources.map(resource => <li key={resource.id}>{resource.name} · {resource.status}
          {resource.resource_id !== null && ' · resource #' + resource.resource_id}
          {resource.processing_status && ' · ' + resource.processing_status}</li>)}</ul>
        <h3>Collector log</h3>
        <ul>{detail.logs.map(log => <li key={log.id}><time>{log.created} UTC</time> · {log.message}{log.item_key && ' · ' + log.item_key}</li>)}</ul>
      </> : <p>Loading collection details…</p>}
    </section>}
    <section className="panel">
      <h2>Saved sources</h2>
      {sources.length ? <ul>{sources.map(source => <li key={source.id}>
        {source.location} · {source.interval_seconds ? 'Every ' + source.interval_seconds + ' seconds' : source.watched ? 'Watched' : 'One-time'}
        {' '}<button disabled={busy} onClick={() => void configure(source, 'run')}>Run again</button>
        {!!(source.interval_seconds || source.watched) && <button disabled={busy} onClick={() => void configure(source, 'disable')}>Disable schedule</button>}
      </li>)}</ul> : <p>No saved sources.</p>}
    </section>
    <section className="panel">
      <h2>Collector inventory</h2>
      <ul>{collectors.map(collector => <li key={collector.kind}>{collector.name} · {
        collector.available ? 'Available' : collector.mode === 'catalog' ? 'Catalog unavailable' : collector.mode}
        {collector.script && <small>{collector.script}</small>}
      </li>)}</ul>
    </section>
  </div>
}
