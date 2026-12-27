import { useCallback, useEffect, useMemo, useState } from 'react'
import { Download, Lock, RotateCw, Save, ZoomIn, ZoomOut } from 'lucide-react'
import { api, ApiError } from './api'

type EvidenceState =
  | 'DETECTED'
  | 'OCR_NOT_DETECTED'
  | 'UNREADABLE'
  | 'NOT_PHOTOGRAPHED'
  | 'CONFIRMED_MISSING'
  | 'NOT_APPLICABLE'
  | 'CONTEXT_REQUIRED'
  | 'CONFLICTING'

type OriginContext =
  | 'DOMESTIC_CONFIRMED'
  | 'IMPORTED_CONFIRMED'
  | 'UNKNOWN'
  | 'CONFLICTING'

type OcrLine = {
  id?: string
  text: string
  confidence?: number | null
  bbox?: number[] | null
}

type ReviewRecord = {
  record_id: string
  source: 'open_pilot' | 'collection'
  product_id: string
  barcode: string
  barcode_registration?: { prefix: string; gs1_member_org: string; is_country_of_origin_proof: boolean }
  split: 'dev' | 'calibration' | 'test'
  frozen: boolean
  modality: string
  image_available: boolean
  image_url: string
  raw_text: string
  edited_transcript: string
  lines: OcrLine[]
  mean_confidence: number | null
  extracted_fields: Array<{ key: string; value?: string; raw?: string; confidence?: number | null }>
  script: string
  quality: { width?: number; height?: number; quality_score?: number; issues?: string[] }
  origin_context: OriginContext
  corrected_values?: Record<string, string>
  field_states: Record<string, EvidenceState>
  complete_panel_coverage: boolean
  verification_status: 'PENDING_HUMAN_VERIFICATION' | 'VERIFIED_BY_HUMAN' | 'NEEDS_RECHECK'
  notes: string
  updated_at?: string | null
  updated_by?: string | null
}

type RecordsResp = {
  summary: { total: number; verified: number; pending: number; frozen: number; filtered: number }
  records: ReviewRecord[]
}

const EVIDENCE_STATES: EvidenceState[] = [
  'DETECTED',
  'OCR_NOT_DETECTED',
  'UNREADABLE',
  'NOT_PHOTOGRAPHED',
  'CONFIRMED_MISSING',
  'NOT_APPLICABLE',
  'CONTEXT_REQUIRED',
  'CONFLICTING',
]

const ORIGIN_OPTIONS: OriginContext[] = [
  'UNKNOWN',
  'DOMESTIC_CONFIRMED',
  'IMPORTED_CONFIRMED',
  'CONFLICTING',
]

const TRACKED_FIELDS = [
  'mrp',
  'net_quantity',
  'product_name',
  'unit_sale_price',
  'manufacturer',
  'packer',
  'importer',
  'country_of_origin',
  'fssai_license',
  'manufacture_date',
  'expiry_date',
  'batch',
  'consumer_care',
  'best_before',
  'barcode',
  'ingredients',
  'nutrition_information',
]

export default function DatasetReview() {
  const [data, setData] = useState<RecordsResp | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [saving, setSaving] = useState(false)

  const [splitFilter, setSplitFilter] = useState<'all' | 'dev' | 'calibration' | 'test'>('all')
  const [statusFilter, setStatusFilter] = useState<'all' | 'pending' | 'verified' | 'uncertain'>('all')
  const [fieldFilter, setFieldFilter] = useState('')
  const [query, setQuery] = useState('')
  const [selectedId, setSelectedId] = useState<string>('')

  const [zoom, setZoom] = useState(1)
  const [rotation, setRotation] = useState(0)
  const [showBoxes, setShowBoxes] = useState(true)

  const [transcript, setTranscript] = useState('')
  const [originCtx, setOriginCtx] = useState<OriginContext>('UNKNOWN')
  const [values, setValues] = useState<Record<string, string>>({})
  const [fieldStates, setFieldStates] = useState<Record<string, EvidenceState>>({})
  const [completeCov, setCompleteCov] = useState(false)
  const [verifyStatus, setVerifyStatus] = useState<ReviewRecord['verification_status']>('PENDING_HUMAN_VERIFICATION')
  const [notes, setNotes] = useState('')

  const load = useCallback(async () => {
    setError('')
    const params = new URLSearchParams({ source: 'all', split: splitFilter, status: statusFilter })
    if (fieldFilter) params.set('field_filter', fieldFilter)
    if (query.trim()) params.set('q', query.trim())
    try {
      const resp = await api<RecordsResp>('/dataset/records?' + params.toString())
      setData(resp)
      if (resp.records.length && !resp.records.some(r => r.record_id === selectedId)) {
        setSelectedId(resp.records[0].record_id)
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to load dataset review records.')
    }
  }, [splitFilter, statusFilter, fieldFilter, query, selectedId])

  useEffect(() => {
    void load()
  }, [load])

  const records = useMemo(() => data?.records ?? [], [data])
  const selectedIndex = useMemo(
    () => records.findIndex(r => r.record_id === selectedId),
    [records, selectedId],
  )
  const active = selectedIndex >= 0 ? records[selectedIndex] : null

  useEffect(() => {
    if (!active) return
    setValues(active.corrected_values ?? {})
    setTranscript(active.edited_transcript ?? active.raw_text ?? '')
    setOriginCtx(active.origin_context || 'UNKNOWN')
    setFieldStates(active.field_states || {})
    setCompleteCov(Boolean(active.complete_panel_coverage))
    setVerifyStatus(active.verification_status || 'PENDING_HUMAN_VERIFICATION')
    setNotes(active.notes || '')
    setZoom(1)
    setRotation(0)
    setNotice('')
  }, [active])

  const stepRecord = useCallback(
    (delta: number) => {
      if (!records.length) return
      const nextIdx = Math.max(0, Math.min(records.length - 1, (selectedIndex < 0 ? 0 : selectedIndex) + delta))
      setSelectedId(records[nextIdx].record_id)
    },
    [records, selectedIndex],
  )

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement | null)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
      if (e.key === 'ArrowRight' || e.key === 'j') stepRecord(1)
      else if (e.key === 'ArrowLeft' || e.key === 'k') stepRecord(-1)
      else if (e.key === 'r') setRotation(prev => (prev + 90) % 360)
      else if (e.key === '+' || e.key === '=') setZoom(prev => Math.min(3, +(prev + 0.25).toFixed(2)))
      else if (e.key === '-') setZoom(prev => Math.max(0.5, +(prev - 0.25).toFixed(2)))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [stepRecord])

  async function saveReview() {
    if (!active || active.frozen || active.source !== 'open_pilot') return
    setSaving(true)
    setError('')
    setNotice('')
    try {
      await api('/dataset/review/' + encodeURIComponent(active.record_id), {
        method: 'PUT',
        body: JSON.stringify({
          edited_transcript: transcript,
          origin_context: originCtx,
          field_states: fieldStates,
          expected_updated_at: active.updated_at ?? null,
          corrected_values: Object.fromEntries(Object.entries(values).filter(([, v]) => v.trim())),
          complete_panel_coverage: completeCov,
          verification_status: verifyStatus,
          notes,
        }),
      })
      setNotice('Review saved.')
      await load()
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Unable to save review.')
    } finally {
      setSaving(false)
    }
  }

  async function exportReviewed() {
    setError('')
    try {
      const payload = await api<Record<string, unknown>>('/dataset/review/export')
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'labelsure-reviewed-annotations.json'
      a.click()
      URL.revokeObjectURL(url)
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Export failed.')
    }
  }

  const pct = data?.summary.total ? Math.round((data.summary.verified / data.summary.total) * 100) : 0

  return (
    <div className="stack">
      <div className="card stack">
        <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
          <div>
            <h1 style={{ margin: 0 }}>Dataset Review</h1>
            <p className="muted" style={{ margin: '4px 0 0' }}>
              Maintainer-only image review. GS1 890 barcodes never prove domestic origin. Frozen test records are read-only.
            </p>
          </div>
          <button className="btn" type="button" onClick={exportReviewed}>
            <Download size={15} /> Export JSON
          </button>
        </div>
        {data && (
          <div>
            <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: 13 }}>
              <span><strong>{data.summary.verified}</strong> / {data.summary.total} verified ({pct}%)</span>
              <span>Pending: <strong>{data.summary.pending}</strong></span>
              <span>Frozen test: <strong>{data.summary.frozen}</strong></span>
              <span>Showing: <strong>{data.summary.filtered}</strong></span>
            </div>
            <div role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}
              style={{ height: 8, background: '#e5e7eb', borderRadius: 4, marginTop: 6, overflow: 'hidden' }}>
              <div style={{ width: `${pct}%`, height: '100%', background: '#0f766e' }} />
            </div>
          </div>
        )}
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <input aria-label="Search records" placeholder="Search barcode, ID, text…" value={query}
            onChange={e => setQuery(e.target.value)} style={{ flex: '1 1 180px', padding: '6px 10px' }} />
          <select aria-label="Filter split" value={splitFilter} onChange={e => setSplitFilter(e.target.value as typeof splitFilter)}>
            <option value="all">All splits</option>
            <option value="dev">dev</option>
            <option value="calibration">calibration</option>
            <option value="test">test (frozen)</option>
          </select>
          <select aria-label="Filter status" value={statusFilter} onChange={e => setStatusFilter(e.target.value as typeof statusFilter)}>
            <option value="all">All statuses</option>
            <option value="pending">Pending review</option>
            <option value="verified">Verified</option>
            <option value="uncertain">Uncertain / low conf</option>
          </select>
          <select aria-label="Filter fields" value={fieldFilter} onChange={e => setFieldFilter(e.target.value)}>
            <option value="">All fields</option>
            <option value="has_mrp">Has MRP</option>
            <option value="missing_mrp">OCR missing MRP</option>
            <option value="missing_qty">OCR missing qty</option>
            <option value="missing_fssai">OCR missing FSSAI</option>
          </select>
        </div>
        {error && <div className="error" role="alert">{error}</div>}
        {notice && <div role="status" style={{ color: '#0f766e', fontSize: 13 }}>{notice}</div>}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: 16 }}>
        <div className="card stack" style={{ maxHeight: 620, overflowY: 'auto' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <strong>Queue ({records.length})</strong>
            <div style={{ display: 'flex', gap: 6 }}>
              <button className="btn" type="button" onClick={() => stepRecord(-1)} disabled={selectedIndex <= 0}>Prev</button>
              <button className="btn" type="button" onClick={() => stepRecord(1)} disabled={selectedIndex < 0 || selectedIndex >= records.length - 1}>Next</button>
            </div>
          </div>
          {!records.length && <p className="muted">No matching records found.</p>}
          {records.map(r => (
            <button key={r.record_id} type="button" onClick={() => setSelectedId(r.record_id)}
              className="card" style={{
                textAlign: 'left', padding: 10, cursor: 'pointer',
                borderColor: r.record_id === selectedId ? '#0f766e' : undefined,
                borderWidth: r.record_id === selectedId ? 2 : 1,
              }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 13 }}>
                <strong>{r.record_id}</strong>
                <span>{r.frozen ? 'frozen' : r.split}</span>
              </div>
              <div className="muted" style={{ fontSize: 12 }}>
                {r.barcode || r.product_id} · {r.verification_status === 'VERIFIED_BY_HUMAN' ? 'verified' : r.verification_status === 'NEEDS_RECHECK' ? 'recheck' : 'pending'}
                {r.mean_confidence !== null ? ` · conf ${Math.round(r.mean_confidence * 100)}%` : ''}
              </div>
            </button>
          ))}
        </div>

        {active && (
          <div className="card stack">
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
              <div>
                <strong>{active.record_id}</strong>{' '}
                {active.frozen && <span style={{ color: '#b45309', fontSize: 12 }}><Lock size={12} /> Frozen test (read-only)</span>}
              </div>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <button className="btn" type="button" aria-label="Zoom out" onClick={() => setZoom(z => Math.max(0.5, +(z - 0.25).toFixed(2)))}><ZoomOut size={14} /></button>
                <button className="btn" type="button" aria-label="Zoom in" onClick={() => setZoom(z => Math.min(3, +(z + 0.25).toFixed(2)))}><ZoomIn size={14} /></button>
                <button className="btn" type="button" aria-label="Rotate 90 degrees" onClick={() => setRotation(r => (r + 90) % 360)}><RotateCw size={14} /></button>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12 }}>
                  <input type="checkbox" checked={showBoxes} onChange={e => setShowBoxes(e.target.checked)} /> Boxes
                </label>
              </div>
            </div>
            <div style={{ overflow: 'auto', background: '#111827', borderRadius: 6, minHeight: 280, maxHeight: 460, display: 'grid', placeItems: 'center', padding: 8 }}>
              {active.image_available ? (
                <div style={{ position: 'relative', transform: `scale(${zoom}) rotate(${rotation}deg)`, transformOrigin: 'center center' }}>
                  <img src={`/api${active.image_url.replace(/^\/api/, '')}`} alt={`Packaging panel ${active.record_id}`}
                    style={{ maxWidth: '100%', maxHeight: 420, display: 'block' }} />
                  {showBoxes && active.lines.some(l => l.bbox && l.bbox.length === 4) && (
                    <svg viewBox="0 0 1 1" preserveAspectRatio="none"
                      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}>
                      {active.lines.map((l, i) => {
                        if (!l.bbox || l.bbox.length !== 4) return null
                        const [x, y, w, h] = l.bbox
                        return <rect key={l.id || i} x={x} y={y} width={w} height={h} fill="none" stroke="#14b8a6" strokeWidth={0.004} />
                      })}
                    </svg>
                  )}
                </div>
              ) : (
                <span style={{ color: '#e5e7eb', fontSize: 13 }}>Image not available locally</span>
              )}
            </div>
            <p className="muted" style={{ fontSize: 12, margin: 0 }}>
              Shortcuts: ←/→ or j/k switch panel · r rotate · +/- zoom · Barcode prefix {active.barcode_registration?.prefix || 'n/a'} ({active.barcode_registration?.gs1_member_org || 'unknown'} — not origin proof)
            </p>
            <div style={{ fontSize: 12 }}>
              <strong>Extracted fields ({active.extracted_fields.length}):</strong>{' '}
              {active.extracted_fields.length
                ? active.extracted_fields.map(f => `${f.key}=${f.value || f.raw || ''}`).join(' · ')
                : 'None detected by OCR'}
            </div>
          </div>
        )}

        {active && (
          <div className="card stack">
            <strong>Human Annotation</strong>
            <label className="stack" style={{ gap: 4, fontSize: 13 }}>
              <span>Editable transcript (raw OCR pre-filled)</span>
              <textarea rows={6} value={transcript} disabled={active.frozen} onChange={e => setTranscript(e.target.value)} />
            </label>
            <label className="stack" style={{ gap: 4, fontSize: 13 }}>
              <span>Origin context (never inferred from 890 barcode)</span>
              <select value={originCtx} disabled={active.frozen} onChange={e => setOriginCtx(e.target.value as OriginContext)}>
                {ORIGIN_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
              </select>
            </label>
            <label className="stack" style={{ gap: 4, fontSize: 13 }}>
              <span>Verification status</span>
              <select value={verifyStatus} disabled={active.frozen} onChange={e => setVerifyStatus(e.target.value as ReviewRecord['verification_status'])}>
                <option value="PENDING_HUMAN_VERIFICATION">PENDING_HUMAN_VERIFICATION</option>
                <option value="VERIFIED_BY_HUMAN">VERIFIED_BY_HUMAN</option>
                <option value="NEEDS_RECHECK">NEEDS_RECHECK</option>
              </select>
            </label>
            <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontSize: 12 }}>
              <input type="checkbox" checked={completeCov} disabled={active.frozen} onChange={e => setCompleteCov(e.target.checked)} />
              Complete relevant panel coverage verified (required for CONFIRMED_MISSING)
            </label>
            <div style={{ maxHeight: 200, overflowY: 'auto', display: 'grid', gap: 6 }}>
              {TRACKED_FIELDS.map(f => (
                <div key={f} style={{ display: 'grid', gap: 5, fontSize: 12, marginBottom: 10 }}>
                  <strong>{f.replace(/_/g, ' ')}</strong>
                  <input aria-label={'Corrected ' + f} placeholder="Reviewed value including unit, if visible"
                    disabled={active.frozen || active.source !== 'open_pilot'} value={values[f] ?? ''}
                    onChange={e => {
                      const value = e.target.value
                      setValues(prev => ({ ...prev, [f]: value }))
                      if (value.trim()) setFieldStates(prev => ({ ...prev, [f]: 'DETECTED' }))
                    }} />
                  <select aria-label={`Evidence state for ${f}`} value={fieldStates[f] || ''} disabled={active.frozen}
                    onChange={e => {
                      const val = e.target.value as EvidenceState | ''
                      setFieldStates(prev => {
                        const next = { ...prev }
                        if (!val) delete next[f]
                        else next[f] = val
                        return next
                      })
                    }}>
                    <option value="">Unreviewed</option>
                    {EVIDENCE_STATES.map(s => <option key={s} value={s}>{s}</option>)}
                  </select>
                </div>
              ))}
            </div>
            <label className="stack" style={{ gap: 4, fontSize: 13 }}>
              <span>Reviewer notes</span>
              <input value={notes} disabled={active.frozen} onChange={e => setNotes(e.target.value)} placeholder="Optional notes…" />
            </label>
            <button className="btn primary" type="button" onClick={saveReview}
              disabled={saving || active.frozen || active.source !== 'open_pilot'}>
              <Save size={14} /> {active.frozen ? 'Frozen test read-only' : saving ? 'Saving…' : 'Save & resume'}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
