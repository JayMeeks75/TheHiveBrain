import { FormEvent, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'
import { dropped } from './uploads'
import type { Upload } from './uploads'

type Resource = {id: number; name: string; category: string; classifier: string; status: string; created: string; attempts: number; body?: string}
type Activity = {id: number; resource_id: number | null; created: string; message: string}
type Summary = {statuses: Record<string, number>; categories: Record<string, number>; events: Activity[]}
type Intake = {name: string; duplicate?: boolean; error?: string}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options)
  if (!response.ok) {
    const result = await response.json()
    throw new Error(typeof result.detail === 'string' ? result.detail : 'The request could not be completed.')
  }
  return response.json()
}

const timestamp = (value: string) => new Date(value.replace(' ', 'T') + 'Z').toLocaleString()
const initial: Summary = {statuses: {}, categories: {}, events: []}

function App() {
  const [summary, setSummary] = useState(initial)
  const [connected, setConnected] = useState(false)
  const [view, setView] = useState<'library' | 'activity'>('library')
  const [resources, setResources] = useState<Resource[]>([])
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState('')
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const [mode, setMode] = useState<'files' | 'note'>('files')
  const [adding, setAdding] = useState(false)
  const [uploads, setUploads] = useState<Upload[]>([])
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [selected, setSelected] = useState<Resource | null>(null)
  const revision = summary.events[0]?.id

  useEffect(() => {
    const stream = new EventSource('/api/stream')
    stream.onopen = () => setConnected(true)
    stream.onerror = () => setConnected(false)
    stream.onmessage = event => setSummary(JSON.parse(event.data))
    const refresh = () => request<Summary>('/api/summary').then(setSummary).catch(() => {})
    void refresh()
    const timer = window.setInterval(() => {
      if (stream.readyState !== EventSource.OPEN) void refresh()
    }, 3000)
    return () => { stream.close(); clearInterval(timer) }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({q: search, category, status, offset: String(offset)})
    const timer = window.setTimeout(() => {
      request<Resource[]>('/api/resources?' + params, {signal: controller.signal})
        .then(setResources).catch(error => {
          if (error.name !== 'AbortError') setNotice(error.message)
        })
    }, 120)
    return () => { controller.abort(); clearTimeout(timer) }
  }, [search, category, status, offset, revision])

  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    setNotice('')
    try {
      const body = new FormData(event.currentTarget)
      if (mode === 'files') {
        if (!uploads.length) throw new Error('Choose or drop at least one file.')
        for (const {file, path} of uploads) body.append('files', file, path)
        const results = await request<Intake[]>('/api/resources', {method: 'POST', body})
        setUploads([])
        setNotice(results.map(result => result.name + ' — ' +
          (result.error || (result.duplicate ? 'Already in library' : 'Queued'))).join('\n'))
      } else {
        const result = await request<{duplicate: boolean}>('/api/notes', {method: 'POST', body})
        setNotice(result.duplicate ? 'This text is already in the library.' : 'Text queued.')
      }
      setOffset(0)
      setAdding(false)
    } catch (error) {
      setNotice((error as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function open(resource: Resource) {
    try {
      setSelected(await request<Resource>('/api/resources/' + resource.id))
    } catch (error) {
      setNotice((error as Error).message)
    }
  }

  async function retry(id: number) {
    try {
      await request('/api/resources/' + id + '/retry', {method: 'POST'})
      setNotice('Retry queued.')
    } catch (error) {
      setNotice((error as Error).message)
    }
  }

  const total = Object.values(summary.statuses).reduce((count, value) => count + value, 0)
  const active = (summary.statuses.queued || 0) + (summary.statuses.processing || 0)
  return (
    <div className="shell">
      <aside>
        <div className="brand"><span aria-hidden="true">⬢</span> HIVE</div>
        <nav aria-label="Workspace">
          <button className={view === 'library' ? 'on' : ''} onClick={() => setView('library')}>▤ <span>Library</span></button>
          <button className={view === 'activity' ? 'on' : ''} onClick={() => setView('activity')}>≋ <span>Activity log</span></button>
        </nav>
        <div className="connection"><i className={connected ? 'live' : ''} />{connected ? 'Live updates' : 'Reconnecting'}</div>
      </aside>
      <main>
        <header>
          <div><p className="eyebrow">YOUR WORKSPACE</p><h1>{view === 'library' ? 'Resource library' : 'Activity log'}</h1></div>
          <button className="primary" onClick={() => setAdding(true)}>＋ Add resources</button>
        </header>
        <section className="metrics" aria-label="Library totals">
          {[['Resources', total], ['Indexed', summary.statuses.ready || 0], ['In progress', active], ['Failed', summary.statuses.failed || 0]].map(([label, value]) =>
            <div key={label}><span>{label}</span><strong>{value}</strong></div>
          )}
        </section>
        {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice('')} aria-label="Dismiss message">×</button></div>}
        {view === 'library' ? (
          <section className="panel" aria-label="Resources">
            <div className="filters">
              <input type="search" aria-label="Search resources" placeholder="Search names and contents…" value={search}
                onChange={event => { setSearch(event.target.value); setOffset(0) }} />
              <select aria-label="Filter by category" value={category} onChange={event => { setCategory(event.target.value); setOffset(0) }}>
                <option value="">All categories</option>
                {Object.entries(summary.categories).map(([name, count]) => <option key={name} value={name}>{name} ({count})</option>)}
              </select>
              <select aria-label="Filter by status" value={status} onChange={event => { setStatus(event.target.value); setOffset(0) }}>
                <option value="">All statuses</option>
                {['queued', 'processing', 'ready', 'failed'].map(value => <option key={value} value={value}>{value}</option>)}
              </select>
            </div>
            {resources.length ? (
              <div className="table-wrap"><table><thead><tr><th>Resource</th><th>Category</th><th>Status</th><th>Added</th></tr></thead>
                <tbody>{resources.map(resource => <tr key={resource.id}>
                  <td><button className="link" onClick={() => void open(resource)}>{resource.name}</button></td>
                  <td>{resource.category || '—'}</td>
                  <td><span className={'badge ' + resource.status}>{resource.status}</span>
                    {resource.status === 'failed' && <button className="link retry" onClick={() => void retry(resource.id)}>Retry</button>}</td>
                  <td>{timestamp(resource.created)}</td>
                </tr>)}</tbody>
              </table></div>
            ) : <div className="empty"><span aria-hidden="true">⬡</span><h2>{total ? 'No matching resources' : 'Your library is empty'}</h2>
              <p>{total ? 'Try a different search or filter.' : 'Upload files or paste text to start building your library.'}</p></div>}
            {(offset > 0 || resources.length === 50) && <footer>
              <button disabled={offset === 0} onClick={() => setOffset(offset - 50)}>Previous</button>
              <span>Page {offset / 50 + 1}</span>
              <button disabled={resources.length < 50} onClick={() => setOffset(offset + 50)}>Next</button>
            </footer>}
          </section>
        ) : (
          <section className="panel" aria-label="Recent activity">
            {summary.events.length ? <ul className="activity">{summary.events.map(event =>
              <li key={event.id}><div>{event.message}{event.resource_id && <small>Resource #{event.resource_id}</small>}</div>
                <time>{timestamp(event.created)}</time></li>
            )}</ul> : <div className="empty"><h2>No activity yet</h2><p>Ingestion and recovery events will appear here.</p></div>}
          </section>
        )}
      </main>
      {adding && <dialog open aria-modal="true" aria-labelledby="add-title" onKeyDown={event => { if (event.key === 'Escape' && !busy) setAdding(false) }}>
        <div className="dialog-header"><h2 id="add-title">Add resources</h2><button disabled={busy} aria-label="Close" onClick={() => setAdding(false)}>×</button></div>
        <div className="tabs">
          <button disabled={busy} className={mode === 'files' ? 'on' : ''} onClick={() => setMode('files')}>Upload files</button>
          <button disabled={busy} className={mode === 'note' ? 'on' : ''} onClick={() => setMode('note')}>Paste text</button>
        </div>
        <form onSubmit={add}>
          {mode === 'files' ? <div className="drop-zone" onDragOver={event => event.preventDefault()}
            onDrop={event => {
              event.preventDefault()
              if (busy) return
              setBusy(true)
              void dropped(event.dataTransfer).then(items => setUploads(current => [...current, ...items]))
                .catch(error => setNotice(String(error))).finally(() => setBusy(false))
            }}>
            <label>Choose files<input multiple type="file" disabled={busy}
              onChange={event => {
                const items = Array.from(event.currentTarget.files ?? [], file => ({file, path: file.name}))
                setUploads(current => [...current, ...items])
                event.currentTarget.value = ''
              }} /></label>
            <label>Choose a folder<input multiple type="file" disabled={busy}
              ref={input => { input?.setAttribute('webkitdirectory', '') }}
              onChange={event => {
                const items = Array.from(event.currentTarget.files ?? [], file => ({file, path: file.webkitRelativePath}))
                setUploads(current => [...current, ...items])
                event.currentTarget.value = ''
              }} /></label>
            <p>Drop files or folders here. {uploads.length} selected.</p>
            {!!uploads.length && <button type="button" disabled={busy} onClick={() => setUploads([])}>Clear selection</button>}
          </div>
            : <><label>Title<input required name="title" maxLength={245} /></label>
              <label>Text<textarea required name="body" rows={8} /></label></>}
          {notice && <p role="status">{notice}</p>}
          <button className="primary" disabled={busy}>{busy ? 'Submitting…' : 'Add to library'}</button>
        </form>
      </dialog>}
      {selected && <dialog open aria-modal="true" aria-labelledby="detail-title" onKeyDown={event => { if (event.key === 'Escape') setSelected(null) }}>
        <div className="dialog-header"><h2 id="detail-title">{selected.name}</h2><button aria-label="Close" onClick={() => setSelected(null)}>×</button></div>
        <p>{[selected.status, selected.category, selected.classifier].filter(Boolean).join(' · ')}</p>
        {selected.body ? <pre>{selected.body}</pre> : <p>No indexed text is available for this resource.</p>}
      </dialog>}
      {(adding || selected) && <div className="overlay" aria-hidden="true" onClick={() => {
        if (!busy) { setAdding(false); setSelected(null) }
      }} />}
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<App />)
