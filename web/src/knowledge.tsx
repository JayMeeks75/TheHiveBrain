import { Fragment, useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { MB, age, band, bytes, gapLabels, jobActions, percent, sparkline, when } from './knowledgeFormat'

type Request = <T>(url: string, options?: RequestInit) => Promise<T>
type Criteria = {required_documents: number; depth: number; authority: number}
type Subtopic = {id: string; name: string; coverage: number; criteria: Criteria; matched_resources: number
  authoritative_resources: number; min_documents: number; min_authoritative: number
  documents_present: number; documents_required: number}
type Subject = {id: string; name: string; priority: number; coverage: number; subtopics: Subtopic[]}
type Check = {name: string; ok: boolean; detail: string; seconds?: number}
type Overview = {
  controls: {mode: string; paused: boolean; emergency: {at: number; reason: string} | null; blocked: string | null; dispatch_blocker: string | null}
  settings: Record<string, number | string>; usage: Record<string, number>
  readiness: {passed: boolean; ran: number | null; current: boolean; checks: Check[]}
  registry: {version: string; subjects: number; subtopics: number; documents: number; error: string | null}
  jobs: Record<string, number>; review_queue: number; last_analysis: number | null
  coverage: number; documents_present: number; subjects: Subject[]
}
type Job = {id: number; kind: string; origin: string; subject_id: string | null; document_id: string | null; url: string
  adapter: string; depth: number; priority: number; reason: string; status: string; error: string | null
  dispatched: number | null; finished: number | null; receipts?: Record<string, number>
  scan?: {status: string; processed: number; bytes: number; discovered: number | null; failed: number} | null}
type Gap = {type: string; subject: string; subtopic: string; document?: string; url: string | null; detail: string; priority: number}
type Health = {url: string; status: string; failures: number; consecutive?: number; last_error?: string | null}
type RegistryDoc = {id: string; title: string; subtopic: string; urls: string[]; adapter: string; depth: number
  active_url: string | null; health: Health[]; license: string | null; present: boolean}
type Registry = {subjects: {id: string; name: string; documents: RegistryDoc[]
  sources: {id: string; title: string; url: string; kind: string; license: string | null; prefixes: string[]}[]}[]; health: Health[]}
type Fresh = {id: string; subject: string; subtopic: string; title: string; status: string; last_collected: number | null
  age_days: number | null; max_age_days: number; last_changed: number | null; revisions: number; checks: number; active_url: string | null}
type Version = {id: number; url: string; revision: number; changed: number; current: number; digest: string; size: number
  license: string | null; license_basis: string | null; detected_version: string | null; collected: string; resource_status: string | null}
type Review = {id: number; name: string; item_key: string; size: number; reason: string | null; checks: {check: string; ok: boolean; detail: string}[]}
type Quality = {subjects: Record<string, number | string>[]; failure_reasons: Record<string, number>
  versions: {versions: number; urls: number; changes: number; bytes: number}; duplicates: number; review: Review[]}
type Growth = {subjects: Record<string, {taken: number; coverage: number; documents: number; versions: number; bytes: number}[]>
  library_daily: {day: string; resources: number; bytes: number}[]; knowledge_daily: {day: string; receipts: number; bytes: number}[]}
type ResearchRequest = {id: number; topic: string; url: string | null; status: string; subject_id: string | null; job_id: number | null; job_status: string | null; created: number}

const tabs = {
  coverage: 'Coverage', missing: 'Missing knowledge', priorities: 'Collection priorities', sources: 'Source registry',
  active: 'Active jobs', schedules: 'Schedules and limits', freshness: 'Freshness', quality: 'Quality',
  growth: 'Growth', requests: 'Research requests',
}
const settingFields: [string, string, 'count' | 'MB' | 'hours' | 'seconds' | 'days' | 'hour'][] = [
  ['max_concurrent_jobs', 'Concurrent jobs', 'count'], ['daily_job_budget', 'Jobs per 24 hours', 'count'],
  ['daily_byte_budget', 'Bytes per 24 hours', 'MB'], ['per_job_max_items', 'Items per job', 'count'],
  ['per_job_max_bytes', 'Bytes per job', 'MB'], ['storage_limit_bytes', 'Knowledge storage limit', 'MB'],
  ['min_free_disk_bytes', 'Free disk reserve', 'MB'], ['window_start_hour', 'Window opens (local hour)', 'hour'],
  ['window_end_hour', 'Window closes (local hour)', 'hour'], ['analysis_interval_seconds', 'Gap analysis interval', 'seconds'],
  ['retry_cooldown_hours', 'Retry cooldown', 'hours'], ['rejection_suppress_days', 'Rejected job suppression', 'days'],
  ['source_failure_threshold', 'Failures before using an alternative', 'count'],
  ['auto_approve_max_depth', 'Automatic approval crawl depth', 'count'],
]

function Meter({value, label}: {value: number; label: string}) {
  return <span className={'meter ' + band(value)} role="img" aria-label={label + ' ' + percent(value)}>
    <i style={{width: percent(value)}} /><b>{percent(value)}</b></span>
}

export function KnowledgeIntelligence({request}: {request: Request}) {
  const [tab, setTab] = useState<keyof typeof tabs>('coverage')
  const [overview, setOverview] = useState<Overview>()
  const [data, setData] = useState<unknown>()
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [expanded, setExpanded] = useState<string>()
  const [history, setHistory] = useState<{id: string; items: Version[]}>()
  const [tick, setTick] = useState(0)

  const refresh = useCallback(() => setTick(value => value + 1), [])
  useEffect(() => {
    const timer = window.setInterval(refresh, 5000)
    return () => clearInterval(timer)
  }, [refresh])
  useEffect(() => {
    const controller = new AbortController()
    request<Overview>('/api/knowledge/overview', {signal: controller.signal}).then(setOverview)
      .catch(error => { if (error.name !== 'AbortError') setNotice(String(error)) })
    const path = {missing: 'gaps', priorities: 'jobs?scope=queue', sources: 'sources', active: 'jobs?scope=active',
      freshness: 'freshness', quality: 'quality', growth: 'growth', requests: 'requests'}[tab as string]
    if (path) request('/api/knowledge/' + path, {signal: controller.signal}).then(setData)
      .catch(error => { if (error.name !== 'AbortError') setNotice(String(error)) })
    return () => controller.abort()
  }, [tab, tick, request])

  async function act(url: string, options: RequestInit = {method: 'POST'}, message?: string) {
    setBusy(true)
    try {
      const result = await request<unknown>(url, options)
      if (message) setNotice(message)
      refresh()
      return result
    } catch (error) { setNotice((error as Error).message) }
    finally { setBusy(false) }
  }

  async function saveSettings(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!overview) return
    const form = new FormData(event.currentTarget)
    const changes: Record<string, number | string> = {}
    for (const [key, , unit] of settingFields) {
      const raw = Number(form.get(key))
      const value = unit === 'MB' ? Math.round(raw * MB) : Math.round(raw)
      if (value !== overview.settings[key]) changes[key] = value
    }
    if (form.get('mode') !== overview.settings.mode) changes.mode = String(form.get('mode'))
    if (!Object.keys(changes).length) return setNotice('No settings changed.')
    await act('/api/knowledge/settings', {method: 'PUT', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(changes)}, 'Settings saved.')
  }

  async function research(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const url = String(values.get('url') || '').trim()
    const result = await act('/api/knowledge/requests', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({topic: values.get('topic'), url: url || null, notes: values.get('notes'), depth: Number(values.get('depth'))})})
    if (result) { form.reset(); setNotice(url ? 'Research job queued for collection.' : 'Request recorded. Matching gaps are prioritized.') }
  }

  async function showHistory(id: string) {
    try { setHistory({id, items: await request<Version[]>('/api/knowledge/versions?document=' + encodeURIComponent(id))}) }
    catch (error) { setNotice(String(error)) }
  }

  const controls = overview?.controls
  const usage = overview?.usage
  const settings = overview?.settings
  const jobRows = (jobs: Job[]) => <div className="table-wrap"><table>
    <thead><tr><th>Priority</th><th>Target</th><th>Status</th><th>Progress</th><th>Controls</th></tr></thead>
    <tbody>{jobs.map(job => <tr key={job.id}>
      <td>{job.priority.toFixed(0)}<small>#{job.id} · {job.kind} · {job.origin}</small></td>
      <td><span className="url">{job.url}</span><small>{job.subject_id ?? 'unassigned'} · {job.adapter}{job.depth ? ' depth ' + job.depth : ''} · {job.reason}</small></td>
      <td><span className={'badge ' + job.status}>{job.status}</span>{job.error && <small>{job.error}</small>}</td>
      <td>{job.scan ? <>{job.scan.processed} items · {bytes(job.scan.bytes)}<small>
        {Object.entries(job.receipts ?? {}).map(([status, count]) => status + ' ' + count).join(' · ')}</small></> : '—'}</td>
      <td>{jobActions[job.status]?.map(action => <button key={action} disabled={busy}
        onClick={() => void act(`/api/knowledge/jobs/${job.id}/${action}`)}>{action}</button>)}</td>
    </tr>)}</tbody></table></div>

  return <div className="knowledge">
    <section className="panel control-bar" aria-label="Collection controls">
      <div>
        <strong>{controls?.emergency ? 'Emergency stop active' : controls?.paused ? 'Collection paused' : 'Collection running'}</strong>
        <small>Mode: {controls?.mode ?? '…'} · Readiness: {overview?.readiness.passed && overview.readiness.current ? 'passed'
          : overview?.readiness.ran ? (overview.readiness.passed ? 'stale (code changed)' : 'failed') : 'not run'}
          {controls?.dispatch_blocker && ' · Dispatch waiting: ' + controls.dispatch_blocker}</small>
        {controls?.emergency && <small>{controls.emergency.reason} · {when(controls.emergency.at)}</small>}
        {overview?.registry.error && <small role="alert">Registry file not loaded; using the previous registry. {overview.registry.error}</small>}
      </div>
      <div className="actions">
        <button disabled={busy} onClick={() => void act('/api/knowledge/analyze', undefined, 'Gap analysis complete.')}>Run gap analysis</button>
        {controls?.paused
          ? <button disabled={busy || !!controls.emergency} onClick={() => void act('/api/knowledge/control/resume')}>Resume collection</button>
          : <button disabled={busy} onClick={() => void act('/api/knowledge/control/pause')}>Pause all collection</button>}
        {controls?.emergency
          ? <button disabled={busy} onClick={() => void act('/api/knowledge/control/clear-stop', undefined, 'Emergency stop cleared. Collection stays paused until resumed.')}>Clear emergency stop</button>
          : <button className="danger" disabled={busy} onClick={() => {
              const reason = window.prompt('Emergency stop halts every collection immediately. Reason:', 'Operator emergency stop')
              if (reason !== null) void act('/api/knowledge/control/emergency-stop', {method: 'POST',
                headers: {'Content-Type': 'application/json'}, body: JSON.stringify({reason})})
            }}>Emergency stop</button>}
      </div>
    </section>
    {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice('')} aria-label="Dismiss message">×</button></div>}
    {overview && <section className="metrics" aria-label="Knowledge totals">
      <div><span>Coverage</span><strong>{percent(overview.coverage)}</strong></div>
      <div><span>Required documents</span><strong>{overview.documents_present}/{overview.registry.documents}</strong></div>
      <div><span>Queued jobs</span><strong>{(overview.jobs.proposed ?? 0) + (overview.jobs.approved ?? 0)}</strong></div>
      <div><span>Awaiting review</span><strong>{overview.review_queue}</strong></div>
    </section>}
    <div className="tabs" role="tablist">{Object.entries(tabs).map(([key, label]) =>
      <button key={key} role="tab" aria-selected={tab === key} className={tab === key ? 'on' : ''}
        onClick={() => { setData(undefined); setTab(key as keyof typeof tabs) }}>{label}</button>)}</div>

    {tab === 'coverage' && overview && <section className="panel">
      <h2>Knowledge coverage</h2>
      <p><small>Registry {overview.registry.version} · {overview.registry.subjects} subjects · {overview.registry.subtopics} subtopics ·
        last analysis {when(overview.last_analysis)}. Coverage weighs required documents 50%, matching depth 30% and authoritative sources 20%.</small></p>
      <div className="table-wrap"><table><thead><tr><th>Subject</th><th>Priority</th><th>Coverage</th><th>Subtopics</th></tr></thead>
        <tbody>{overview.subjects.map(subject => <Fragment key={subject.id}>
          <tr>
            <td><button className="link" aria-expanded={expanded === subject.id}
              onClick={() => setExpanded(expanded === subject.id ? undefined : subject.id)}>{subject.name}</button></td>
            <td>{subject.priority}</td><td><Meter value={subject.coverage} label={subject.name} /></td>
            <td>{subject.subtopics.filter(item => item.coverage >= 0.999).length}/{subject.subtopics.length} complete</td>
          </tr>
          {expanded === subject.id && subject.subtopics.map(topic => <tr key={topic.id} className="subrow">
            <td>{topic.name}</td><td />
            <td><Meter value={topic.coverage} label={topic.name} /></td>
            <td><small>Documents {topic.documents_present}/{topic.documents_required} · Matching {topic.matched_resources}/{topic.min_documents}
              · Authoritative {topic.authoritative_resources}/{topic.min_authoritative}</small></td>
          </tr>)}
        </Fragment>)}</tbody></table></div>
    </section>}

    {tab === 'missing' && Array.isArray(data) && <section className="panel">
      <h2>Missing knowledge report</h2>
      {(data as Gap[]).length ? <div className="table-wrap"><table><thead><tr><th>Priority</th><th>Gap</th><th>Subject</th><th>Detail</th></tr></thead>
        <tbody>{(data as Gap[]).map((gap, index) => <tr key={index}>
          <td>{gap.priority.toFixed(0)}</td><td>{gapLabels[gap.type] ?? gap.type}</td>
          <td>{gap.subject} / {gap.subtopic}{gap.document && <small>{gap.document}</small>}</td>
          <td>{gap.detail}{gap.url && <small className="url">{gap.url}</small>}</td>
        </tr>)}</tbody></table></div> : <p>No gaps against the registry.</p>}
    </section>}

    {tab === 'priorities' && Array.isArray(data) && <section className="panel">
      <div className="dialog-header"><h2>Collection priorities</h2>
        <button disabled={busy || !overview?.readiness.passed || !overview.readiness.current}
          title="Requires a passing readiness self-test"
          onClick={() => void act('/api/knowledge/jobs/approve-top?count=10', undefined, 'Top 10 jobs approved.')}>Approve top 10</button></div>
      <p><small>Jobs are proposed by gap analysis. In manual mode nothing is collected until you approve it.</small></p>
      {(data as Job[]).length ? jobRows(data as Job[]) : <p>No proposed or approved jobs. Run gap analysis to propose jobs.</p>}
    </section>}

    {tab === 'active' && Array.isArray(data) && <section className="panel">
      <h2>Active collection jobs</h2>
      {(data as Job[]).length ? jobRows(data as Job[]) : <p>No jobs are collecting, verifying or awaiting review.</p>}
    </section>}

    {tab === 'sources' && !!data && 'subjects' in (data as Registry) && <section className="panel">
      <h2>Authoritative source registry</h2>
      {(data as Registry).subjects.map(subject => <details key={subject.id}>
        <summary>{subject.name} · {subject.sources.length} sources · {subject.documents.length} required documents</summary>
        <ul>{subject.sources.map(source => <li key={source.id}>{source.title} · {source.kind} · {source.license ?? 'license not declared'}
          <small className="url">{source.url}</small></li>)}</ul>
        <div className="table-wrap"><table><thead><tr><th>Document</th><th>URLs and health</th><th>State</th></tr></thead>
          <tbody>{subject.documents.map(doc => <tr key={doc.id}>
            <td>{doc.title}<small>{doc.subtopic} · {doc.adapter}{doc.depth ? ' depth ' + doc.depth : ''}</small></td>
            <td>{doc.health.map(item => <small key={item.url} className="url">
              {item.url === doc.active_url ? '▶ ' : ''}{item.url} · {item.status}{item.failures ? ' · ' + item.failures + ' failures' : ''}</small>)}</td>
            <td>{doc.present ? 'Indexed' : doc.active_url ? 'Missing' : 'All sources failed'}</td>
          </tr>)}</tbody></table></div>
      </details>)}
      <h3>Failed and degraded sources</h3>
      {(data as Registry).health.filter(item => item.status !== 'healthy').length
        ? <ul>{(data as Registry).health.filter(item => item.status !== 'healthy').map(item => <li key={item.url}>
          <span className="url">{item.url}</span> · {item.status} · {item.failures} failures<small>{item.last_error}</small></li>)}</ul>
        : <p>No failing sources.</p>}
    </section>}

    {tab === 'schedules' && overview && settings && usage && <section className="panel">
      <h2>Collection schedules and limits</h2>
      <ul className="usage">
        <li>Active jobs {usage.active_jobs}/{settings.max_concurrent_jobs}</li>
        <li>Jobs in 24 hours {usage.jobs_24h}/{settings.daily_job_budget}</li>
        <li>Collected in 24 hours {bytes(usage.bytes_24h)} of {bytes(Number(settings.daily_byte_budget))}</li>
        <li>Knowledge storage {bytes(usage.storage_bytes)} of {bytes(Number(settings.storage_limit_bytes))}</li>
        <li>Free disk {bytes(usage.free_disk_bytes)} (reserve {bytes(Number(settings.min_free_disk_bytes))})</li>
      </ul>
      <form onSubmit={saveSettings} className="settings-grid" key={JSON.stringify(settings)}>
        <label>Collection mode<select name="mode" defaultValue={String(settings.mode)}>
          <option value="manual">Manual approval</option>
          <option value="automatic" disabled={!overview.readiness.passed || !overview.readiness.current}>Automatic (requires readiness)</option>
        </select></label>
        {settingFields.map(([key, label, unit]) => <label key={key}>{label}
          <input name={key} type="number" min={0} step={unit === 'MB' ? 'any' : 1}
            defaultValue={unit === 'MB' ? Number(settings[key]) / MB : Number(settings[key])} />
          <small>{unit === 'MB' ? 'Megabytes' : unit === 'hour' ? '0–24, local time' : unit}</small></label>)}
        <button className="primary" disabled={busy}>Save settings</button>
      </form>
      <h3>Readiness self-test</h3>
      <p><small>Automatic mode and bulk approval stay locked until ingestion, storage, recovery, resource-limit and verification
        checks pass for the current code. Last run {when(overview.readiness.ran)}.</small></p>
      <ul>{overview.readiness.checks.map(check => <li key={check.name}>{check.ok ? '✓' : '✗'} {check.name} · {check.detail}</li>)}</ul>
      <button disabled={busy} onClick={() => void act('/api/knowledge/readiness/run', undefined, 'Readiness self-test finished.')}>Run readiness self-test</button>
    </section>}

    {tab === 'freshness' && Array.isArray(data) && <section className="panel">
      <h2>Documentation freshness</h2>
      <div className="table-wrap"><table><thead><tr><th>Document</th><th>Status</th><th>Age</th><th>Versions</th><th /></tr></thead>
        <tbody>{(data as Fresh[]).map(doc => <tr key={doc.id}>
          <td>{doc.title}<small>{doc.subject} / {doc.subtopic}</small></td>
          <td><span className={'badge ' + doc.status}>{doc.status}</span></td>
          <td>{age(doc.age_days)} of {doc.max_age_days} d<small>Last collected {when(doc.last_collected)}</small></td>
          <td>{doc.revisions} revisions · {doc.checks} checks<small>Last change {when(doc.last_changed)}</small></td>
          <td>{doc.checks > 0 && <button className="link" onClick={() => void showHistory(doc.id)}>History</button>}</td>
        </tr>)}</tbody></table></div>
      {history && <div className="history">
        <div className="dialog-header"><h3>Version history · {history.id}</h3><button onClick={() => setHistory(undefined)}>Close</button></div>
        <ul>{history.items.map(item => <li key={item.id}>r{item.revision}{item.current ? ' (current)' : ''} · {item.changed ? 'changed' : 'unchanged'} ·
          {' '}{item.collected} UTC · {bytes(item.size)} · {item.detected_version ?? 'no version label'} · {item.license ?? 'license unknown'}
          {item.license_basis && ` (${item.license_basis})`}
          <small className="url">{item.url} · sha256 {item.digest.slice(0, 16)}…</small>
          <a href={`/api/knowledge/versions/${item.id}/original`} download>Download original</a></li>)}</ul>
      </div>}
    </section>}

    {tab === 'quality' && !!data && 'failure_reasons' in (data as Quality) && <section className="panel">
      <h2>Knowledge quality report</h2>
      <p>{(data as Quality).versions.versions} recorded versions across {(data as Quality).versions.urls} URLs ·
        {' '}{(data as Quality).versions.changes} content changes · {bytes((data as Quality).versions.bytes)} · {(data as Quality).duplicates} duplicate receipts</p>
      <div className="table-wrap"><table><thead><tr><th>Subject</th><th>Verified</th><th>Accepted</th><th>Rejected</th><th>Review</th><th>License known</th><th>Contains code</th></tr></thead>
        <tbody>{(data as Quality).subjects.map(row => <tr key={String(row.subject_id)}>
          <td>{row.subject_id}</td><td>{row.verified}</td><td>{row.accepted}</td><td>{row.rejected}</td><td>{row.review}</td>
          <td>{row.licensed}<small>{row.license_detected} detected in content</small></td><td>{row.contains_code}</td>
        </tr>)}</tbody></table></div>
      <h3>Verification failures by check</h3>
      {Object.keys((data as Quality).failure_reasons).length ? <ul>{Object.entries((data as Quality).failure_reasons).map(([check, count]) =>
        <li key={check}>{check} · {count}</li>)}</ul> : <p>No failed checks.</p>}
      <h3>Manual review queue</h3>
      {(data as Quality).review.length ? <ul>{(data as Quality).review.map(item => <li key={item.id}>
        {item.name} · {bytes(item.size)} · {item.reason}<small className="url">{item.item_key}</small>
        <button disabled={busy} onClick={() => void act(`/api/knowledge/review/${item.id}/approve`)}>Approve for indexing</button>
        <button disabled={busy} onClick={() => void act(`/api/knowledge/review/${item.id}/reject`)}>Reject</button></li>)}</ul>
        : <p>Nothing is waiting for review.</p>}
    </section>}

    {tab === 'growth' && !!data && 'library_daily' in (data as Growth) && <section className="panel">
      <h2>Historical growth</h2>
      <div className="table-wrap"><table><thead><tr><th>Subject</th><th>Coverage trend</th><th>Latest</th><th>Versions</th></tr></thead>
        <tbody>{Object.entries((data as Growth).subjects).map(([subject, points]) => <tr key={subject}>
          <td>{subject}</td>
          <td><svg width="120" height="28" role="img" aria-label={subject + ' coverage history'}>
            <polyline points={sparkline(points.map(point => point.coverage))} fill="none" stroke="currentColor" strokeWidth="2" /></svg></td>
          <td>{percent(points.at(-1)?.coverage)}<small>{when(points.at(-1)?.taken)}</small></td>
          <td>{points.at(-1)?.versions ?? 0} · {bytes(points.at(-1)?.bytes)}</td>
        </tr>)}</tbody></table></div>
      <h3>Library growth by day</h3>
      <ul>{(data as Growth).library_daily.map(day => <li key={day.day}>{day.day} · {day.resources} resources · {bytes(day.bytes)}</li>)}</ul>
      <h3>Knowledge collection by day</h3>
      {(data as Growth).knowledge_daily.length ? <ul>{(data as Growth).knowledge_daily.map(day =>
        <li key={day.day}>{day.day} · {day.receipts} receipts · {bytes(day.bytes)}</li>)}</ul> : <p>No knowledge collected yet.</p>}
    </section>}

    {tab === 'requests' && Array.isArray(data) && <section className="panel">
      <h2>Manual research requests</h2>
      <form onSubmit={research}>
        <label>Topic<input name="topic" required minLength={3} maxLength={300} placeholder="For example: SQLite WAL checkpoints" /></label>
        <label>Source URL (optional)<input name="url" type="url" maxLength={2000} placeholder="https://official.example/docs/page" />
          <small>With a URL, HIVE collects it as an approved job and verifies it before indexing. Without one, matching gaps are prioritized.</small></label>
        <label>Crawl depth<select name="depth" defaultValue="0"><option value="0">This page only</option>
          <option value="1">Linked pages under the same path</option><option value="2">Two levels under the same path</option></select></label>
        <label>Notes<textarea name="notes" rows={2} maxLength={2000} /></label>
        <button className="primary" disabled={busy}>Submit request</button>
      </form>
      <ul>{(data as ResearchRequest[]).map(item => <li key={item.id}>{item.topic} · {item.status}
        {item.job_status && ' · job ' + item.job_status}{item.subject_id && ' · ' + item.subject_id}
        {item.url && <small className="url">{item.url}</small>}<small>{when(item.created)}</small></li>)}</ul>
    </section>}
  </div>
}
