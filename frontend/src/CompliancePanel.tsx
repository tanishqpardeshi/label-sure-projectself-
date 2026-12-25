import { useState } from 'react'
import { AlertTriangle, CheckCircle2, FlaskConical, Play, Search, ShieldAlert } from 'lucide-react'
import { api, post, type User } from './api'
import { useData } from './data'

type RegistryCounts = {
  sources_total: number; source_verified: number; source_identified: number; source_pending: number
  sources_approved: number; rule_records_total: number; rule_families_implemented: number
  rules_approved: number; rules_active: number
}
type SourceItem = {
  code: string; framework_code: string; topic: string; clause: string; official_url: string
  gazette_ref: string; amendment_ref: string; effective_from: string; source_status: string
  implementation_status: string; approval_status: string; interpretation_limitations?: string
}
type FixtureItem = { id: string; name: string; expected_outcome: string; last_actual: string; last_passed: boolean | null }
type HistoryItem = { id: string; actor_id: string; action: string; reason: string; previous_state: string; new_state: string; created_at: string }
type RuleRecord = {
  id: string; rule_id: string; version: number; title: string; framework_code: string; source_code: string
  operator: string; severity: string; state: string; approval_status: string; active: boolean
  applicability: Record<string, unknown>; exemptions: string[]; review_note: string
  definition: Record<string, unknown>; fixtures?: FixtureItem[]; history?: HistoryItem[]
}
type SandboxFinding = {
  rule_id: string; version: number; title: string; legal_framework: string; regulatory_reference: string
  applicability_status: string; approval_status: string; outcome?: string; reason: string
  correction?: string; human_review_required?: boolean; ocr_confidence?: number | null
}
type SandboxResult = {
  mode: string; banner: string; overall_outcome: string; approved_applicable_count: number
  counts: Record<string, number>
  verified_findings: SandboxFinding[]; unverified_declarations: SandboxFinding[]
  missing_context: SandboxFinding[]; exempt_or_non_applicable: SandboxFinding[]
  draft_simulation_findings: SandboxFinding[]
}

export function SandboxRunner({ analysisId }: { analysisId: string }) {
  const [result, setResult] = useState<SandboxResult>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run() {
    setBusy(true); setError('')
    try {
      setResult(await post<SandboxResult>('/compliance/sandbox/evaluate', { analysis_id: analysisId }))
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  return <div className="rv-ladder">
    <div className="card rv-ladder" style={{ borderLeft: '4px solid #874900' }}>
      <div className="rv-line">
        <ShieldAlert size={18} color="#874900" />
        <strong>DRAFT REGULATORY SIMULATION — NOT AN OFFICIAL COMPLIANCE DETERMINATION</strong>
      </div>
      <p className="rv-meta">
        Tests inactive draft rules (R-01–R-13) against this saved snapshot without altering official report findings.
        Confirmed failures require approved active rules.
      </p>
      <div className="rv-actions">
        <button className="btn primary" disabled={busy} onClick={run}>
          <FlaskConical size={16} />{busy ? 'Running simulation…' : 'Run draft simulation'}
        </button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
    {result && <div className="rv-ladder">
      <div className="rv-rule-summary-bar">
        <div className="rv-rule-stat"><span className="rv-meta">Official outcome</span><strong>{result.overall_outcome}</strong></div>
        <div className="rv-rule-stat"><span className="rv-meta">Approved active</span><strong>{result.approved_applicable_count}</strong></div>
        <div className="rv-rule-stat"><span className="rv-meta">Draft findings</span><strong>{result.counts.draft_simulation_findings}</strong></div>
        <div className="rv-rule-stat"><span className="rv-meta">Missing context</span><strong>{result.counts.missing_context}</strong></div>
        <div className="rv-rule-stat"><span className="rv-meta">Exempt / N/A</span><strong>{result.counts.exempt_or_non_applicable}</strong></div>
      </div>
      {result.draft_simulation_findings.length > 0 && <section className="card rv-ladder">
        <h3>Draft simulation findings (non-official)</h3>
        {result.draft_simulation_findings.map(f => <div key={f.rule_id} className="rv-ladder" style={{ borderTop: '1px solid #d8e2e9', paddingTop: 8 }}>
          <div className="rv-spread">
            <strong>{f.rule_id} · {f.title}</strong>
            <span className="rv-tag" data-state={f.outcome === 'Pass' ? 'pass' : f.outcome === 'Warning' ? 'warn' : 'info'}>{f.outcome} (DRAFT)</span>
          </div>
          <small className="rv-meta">{f.legal_framework} · {f.regulatory_reference} · Confidence: {f.ocr_confidence ?? 'n/a'} · {f.approval_status}</small>
          <p>{f.reason}</p>
          {f.correction && <small>{f.correction}</small>}
        </div>)}
      </section>}
      {result.missing_context.length > 0 && <section className="card rv-ladder">
        <h3>Missing context</h3>
        {result.missing_context.map(f => <div key={f.rule_id} className="rv-spread"><small><strong>{f.rule_id}</strong> · {f.title}</small><small>{f.reason}</small></div>)}
      </section>}
      {result.exempt_or_non_applicable.length > 0 && <section className="card rv-ladder">
        <h3>Exempt / non-applicable checks</h3>
        {result.exempt_or_non_applicable.map(f => <div key={f.rule_id} className="rv-spread"><small><strong>{f.rule_id}</strong> · {f.title} ({f.applicability_status})</small><small>{f.reason}</small></div>)}
      </section>}
    </div>}
  </div>
}

export default function ComplianceRegistry({ user }: { user: User }) {
  const [fw, setFw] = useState('')
  const [query, setQuery] = useState('')
  const [selId, setSelId] = useState('')
  const [note, setNote] = useState('')
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const rulesRes = useData<{ counts: RegistryCounts; items: RuleRecord[] }>(
    '/compliance/rules' + (fw || query ? `?framework=${encodeURIComponent(fw)}&q=${encodeURIComponent(query)}` : '')
  )
  const regRes = useData<{ counts: RegistryCounts; sources: SourceItem[] }>(
    '/compliance/registry' + (fw || query ? `?framework=${encodeURIComponent(fw)}&q=${encodeURIComponent(query)}` : '')
  )
  const items = rulesRes.data?.items || []
  const current = items.find(r => r.id === selId) || items[0]
  const counts = rulesRes.data?.counts

  async function act(path: string, body?: object) {
    setBusy(true); setErr(''); setMsg('')
    try {
      await api(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined })
      setMsg('Action recorded.')
      rulesRes.refresh()
      regRes.refresh()
    } catch (e) { setErr((e as Error).message) }
    finally { setBusy(false) }
  }

  return <div className="rv-ladder">
    <div className="card rv-ladder" style={{ borderLeft: '4px solid #874900' }}>
      <div className="rv-line"><AlertTriangle size={18} color="#874900" /><strong>All 13 candidate families (R-01–R-13) remain unapproved drafts. Qualified human sign-off required before publication.</strong></div>
      {counts && <div className="rv-rule-summary-bar">
        <div className="rv-rule-stat"><span className="rv-meta">Sources verified</span><strong>{counts.source_verified}/{counts.sources_total}</strong></div>
        <div className="rv-rule-stat"><span className="rv-meta">Draft families</span><strong>{counts.rule_families_implemented}</strong></div>
        <div className="rv-rule-stat"><span className="rv-meta">Approved rules</span><strong>{counts.rules_approved}</strong></div>
        <div className="rv-rule-stat"><span className="rv-meta">Active published</span><strong>{counts.rules_active}</strong></div>
      </div>}
    </div>
    <div className="rv-split">
      <label><Search size={14} /> Search<input placeholder="Rule ID, clause or topic" value={query} onChange={e => setQuery(e.target.value)} /></label>
      <label>Framework<select value={fw} onChange={e => setFw(e.target.value)}>
        <option value="">All frameworks</option>
        <option value="LMPC">LMPC Rules 2011</option>
        <option value="LM_ACT">LM Act 2009 / General Rules</option>
        <option value="FSSAI">FSSAI Regulations</option>
        <option value="CP_ECOM">Consumer Protection / E-Commerce</option>
        <option value="BIS">BIS Act 2016</option>
        <option value="STATE">State Enforcement</option>
      </select></label>
    </div>
    {err && <p className="error" role="alert">{err}</p>}
    {msg && <p role="status" className="rv-meta">{msg}</p>}
    <div className="rv-layout rv-editor">
      <aside className="rv-ladder">
        <h2>Draft rules ({items.length})</h2>
        <div className="card rv-flat rv-list">
          {items.map(r => <button key={r.id} className="rv-version" aria-pressed={current?.id === r.id} onClick={() => setSelId(r.id)}>
            <span className="rv-spread"><strong>{r.rule_id} v{r.version}</strong><span className="rv-tag" data-state={r.active ? 'pass' : 'info'}>{r.state}</span></span>
            <small>{r.title}</small>
          </button>)}
        </div>
      </aside>
      {current && <section className="card rv-ladder">
        <div className="rv-spread">
          <h2>{current.rule_id} v{current.version} · {current.title}</h2>
          <span className="rv-tag" data-state={current.active ? 'pass' : 'warn'}>{current.approval_status}</span>
        </div>
        <dl className="rv-dl">
          <dt>Framework</dt><dd>{current.framework_code}</dd>
          <dt>Source</dt><dd>{current.source_code} · {String(current.definition.regulatory_reference || '')}</dd>
          <dt>Gazette / Amendment</dt><dd>{String(current.definition.gazette_ref || '')} · {String(current.definition.amendment_ref || '')}</dd>
          <dt>Operator</dt><dd>{current.operator}</dd>
          <dt>Applicability</dt><dd>{JSON.stringify(current.applicability)}</dd>
          <dt>Exemptions</dt><dd>{current.exemptions.join('; ') || 'None'}</dd>
          <dt>Limitations</dt><dd>{String(current.definition.interpretation_limitations || '')}</dd>
        </dl>
        {user.role === 'maintainer' && <div className="rv-ladder">
          <div className="rv-actions">
            <button className="btn" disabled={busy} onClick={() => act(`/compliance/rules/${current.id}/fixtures/run`)}>
              <Play size={15} />Run fixtures
            </button>
          </div>
          <label>Governance note<input maxLength={500} placeholder="Required for submit, decision, publish or retire" value={note} onChange={e => setNote(e.target.value)} /></label>
          <div className="rv-actions">
            {current.state === 'draft' && <button className="btn" disabled={busy || note.trim().length < 3} onClick={() => act(`/compliance/rules/${current.id}/submit`, { reason: note })}>Submit for review</button>}
            {current.state === 'in_review' && <>
              <button className="btn" disabled={busy || note.trim().length < 5} onClick={() => act(`/compliance/rules/${current.id}/decision`, { decision: 'approve', reason: note })}>Approve (different actor)</button>
              <button className="btn" disabled={busy || note.trim().length < 5} onClick={() => act(`/compliance/rules/${current.id}/decision`, { decision: 'reject', reason: note })}>Reject</button>
            </>}
            {current.state === 'approved' && <button className="btn primary" disabled={busy || note.trim().length < 3} onClick={() => act(`/compliance/rules/${current.id}/publish`, { reason: note })}>Publish</button>}
            {current.state !== 'retired' && <button className="btn" disabled={busy || note.trim().length < 3} onClick={() => act(`/compliance/rules/${current.id}/retire`, { reason: note })}>Retire</button>}
          </div>
        </div>}
        {current.fixtures && current.fixtures.length > 0 && <details>
          <summary>Fixtures ({current.fixtures.length})</summary>
          <div className="rv-ladder">
            {current.fixtures.map(fx => <div className="rv-spread" key={fx.id}>
              <small>{fx.name} · expected {fx.expected_outcome}</small>
              <span className="rv-tag" data-state={fx.last_passed ? 'pass' : 'info'}>
                {fx.last_passed ? <CheckCircle2 size={13} /> : null}{fx.last_actual || 'Not run'}
              </span>
            </div>)}
          </div>
        </details>}
        {current.history && current.history.length > 0 && <details>
          <summary>Approval & audit history ({current.history.length})</summary>
          {current.history.map(h => <div className="rv-spread" key={h.id}>
            <small><strong>{h.action}</strong> ({h.previous_state} → {h.new_state})</small>
            <small>{h.reason}</small>
          </div>)}
        </details>}
      </section>}
    </div>
    {regRes.data && <details className="card">
      <summary>Regulatory source register ({regRes.data.sources.length} entries)</summary>
      <div className="rv-ladder" style={{ marginTop: 10 }}>
        {regRes.data.sources.map(src => <div className="rv-spread" key={src.code} style={{ borderTop: '1px solid #d8e2e9', paddingTop: 6 }}>
          <small><strong>{src.code}</strong> · {src.topic} ({src.clause}) — {src.gazette_ref}</small>
          <span className="rv-tag" data-state={src.source_status === 'SOURCE_VERIFIED' ? 'pass' : 'warn'}>{src.source_status}</span>
        </div>)}
      </div>
    </details>}
  </div>
}
