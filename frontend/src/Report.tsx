import {IndiaReport} from './India'
import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle, ArrowLeft, ArrowRight, ChevronDown, CircleCheck, CircleHelp, CircleX,
  Download, FileJson, Flag, Focus, ImageOff, Info, Minus, Plus, RotateCcw, Scale, ScanLine,
  ShieldAlert, Soup, TriangleAlert
} from 'lucide-react'
import { DISCLAIMER, DEMO, type Analysis, type User, type go, type Field, type Region } from './api'
import { ReviewPanel } from './Review'
import './review.css'

type Result = 'Pass' | 'Fail' | 'Warning' | 'Unverified'
type Box = [number, number, number, number]
type Code = {
  code: string; format: string; identity: string; details: string
  image_id: string; box?: Box; valid: boolean | null; source: string | null; retrieved_at: string | null
}
type Check = {
  id: string; title: string; outcome: Result; reason: string; correction: string; source: string
  clause: string; severity: string; region_ids: string[]; confidence: number | null
  inputs: Field[]; condition: string; applicability: string; threshold?: number
}
export type Snapshot = {
  id: string; name: string; created_at: string; completed_at: string; version: number; mode: string
  context: { category: string; origin: string; jurisdiction: string; date: string; exception: string; region: string }
  pack: { threshold: number; rules: Array<{ id: string; threshold: number | null; inputs: string[] }> }
  images: Array<{ id: string; panel: string; filename: string }>
  fields: Field[]; regions: Region[]; codes: Code[]; engines: string[]; notices: string[]
  parent_id: string | null; revision: { field_key: string; before: Field[]; after: Field; actor: string; reason: string } | null
  coverage: {checked: number; unresolved: number}; severity_counts: {blocking: number; advisory: number}
  outcome: Result | 'No applicable checks'; needs_review: boolean
  counts: Record<Result, number>; checks: Check[]; exclusions: Array<{ id: string; title: string; reason: string }>
}
type Props = { user: User; analysis: Analysis; go: typeof go; refresh: () => void }
type Show = (region: Region) => void
const outcomeIcons = { Pass: CircleCheck, Fail: CircleX, Warning: TriangleAlert, Unverified: CircleHelp }
const results: Result[] = ['Pass', 'Fail', 'Warning', 'Unverified']
const imagePath = (id: string) => '/api/images/' + encodeURIComponent(id)
const stamp = (value: string) => new Date(value).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
const confidence = (value: number | null) => value == null ? 'Unavailable' : String(value)
const fieldValue = (f: Field) => f.unit === 'INR' ? '₹' + f.value : [f.value, f.unit].filter(Boolean).join(' ') || 'Unreadable'
const codeRegion = (c: Code, i: number): Region => ({
  id: 'code-' + i, image_id: c.image_id, box: c.box!, text: c.code, confidence: null
})
export function Outcome({ value, large = false }: { value: string; large?: boolean }) {
  const Icon = outcomeIcons[value as Result] ?? Info
  return <span className={large ? 'rv-tag rv-outcome' : 'rv-tag'} data-state={value.toLowerCase()}>
    <Icon size={large ? 19 : 14} />{value}
  </span>
}

function Viewer({ report, selected, panel, setPanel, inspect }: {
  report: Snapshot; selected: Region | null; panel: string; setPanel: (id: string) => void; inspect: Show
}) {
  const [zoom, setZoom] = useState(1)
  const [ratio, setRatio] = useState(1)
  const [failed, setFailed] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const viewport = useRef<HTMLDivElement>(null)
  const marker = useRef<HTMLButtonElement>(null)
  const image = report.images.find(i => i.id === panel)
  const regions = report.regions.filter(r => r.image_id === panel)
  const codes = report.codes.map(codeRegion).filter(c => c.image_id === panel && c.box)
  const fields = report.fields.filter(f => selected && f.region_ids.includes(selected.id))
  useEffect(() => {
    const el = marker.current
    const view = viewport.current
    if (!view || !el || !loaded) return
    const box = el.getBoundingClientRect(), frame = view.getBoundingClientRect()
    view.scrollBy({
      top: box.top + box.height / 2 - frame.top - frame.height / 2,
      left: box.left + box.width / 2 - frame.left - frame.width / 2,
    })
  }, [selected, loaded, zoom])

  if (!image) return <div className="card rv-line"><ImageOff size={18} />No evidence panel is available.</div>
  return <section className="card rv-flat rv-viewer rv-lift" aria-label="Photo evidence">
    <div className="rv-toolbar">
      <select className="rv-fit" aria-label="Evidence panel" value={panel} onChange={e => setPanel(e.target.value)}>
        {report.images.map((img, i) => <option value={img.id} key={img.id}>{i+1} · {img.panel}</option>)}
      </select>
      <div className="rv-line">
        <button className="icon-btn" aria-label="Zoom out" disabled={zoom <= 1} onClick={() => setZoom(zoom - .5)}><Minus size={16}/></button>
        <button className="rv-link" aria-label="Fit image" onClick={() => setZoom(1)}>{zoom * 100}%</button>
        <button className="icon-btn" aria-label="Zoom in" disabled={zoom >= 4} onClick={() => setZoom(zoom + .5)}><Plus size={16}/></button>
      </div>
    </div>
    {failed ? <div role="alert" className="rv-pad rv-line"><ImageOff size={18} />Photo unavailable.
      <button className="rv-link" onClick={() => setFailed(false)}>Retry</button>
    </div> : <div ref={viewport} className="rv-viewport" tabIndex={0} aria-label="Scrollable photo">
      <div className="rv-plate" style={{ width: 'min(' + (100 * zoom) + '%, ' + (51 * ratio * zoom) + 'vh, ' + (575 * ratio * zoom) + 'px)' }}>
        <img alt={image.panel + ' panel · ' + image.filename} src={imagePath(image.id)}
          onLoad={e => { setRatio(e.currentTarget.naturalWidth / e.currentTarget.naturalHeight); setLoaded(true) }}
          onError={() => setFailed(true)} />
        {loaded && [...regions, ...codes].map(r => {
          const [x,y,w,h] = r.box, active = selected?.id === r.id
          return <button key={r.id} className="rv-box" ref={active ? marker : undefined}
            style={{ left: x*100+'%', top: y*100+'%', width: w*100+'%', height: h*100+'%' }}
            title={r.text} onClick={() => inspect(r)} aria-pressed={active} aria-label={'Inspect region · ' + r.text} />
        })}
      </div>
    </div>}
    <div className="rv-pad rv-ladder">
      {report.images.length > 1 && <div className="rv-filmstrip">
        {report.images.map(img => <button key={img.id} aria-pressed={panel === img.id} onClick={() => setPanel(img.id)}>
          <img src={imagePath(img.id)} alt="" />{img.panel}
        </button>)}
      </div>}
      <div aria-live="polite" className="rv-meta">
        {selected ? <>
          <div className="rv-quote"><strong>{selected.text}</strong></div>
          {fields.length > 0 && <p>{fields.map(f => f.label + ' · ' + fieldValue(f)).join(' / ')}</p>}
          <p>Region confidence · {confidence(selected.confidence)}</p>
        </> : regions.length ? 'Select an outline to inspect the reading and linked fields.' : 'No text regions were detected on this panel.'}
      </div>
    </div>
  </section>
}

function Evidence({ ids, report, show }: { ids: string[]; report: Snapshot; show: Show }) {
  const links = report.regions.filter(r => ids.includes(r.id))
  if (!links.length) return <span className="rv-meta rv-line"><ImageOff size={14}/>No linked region</span>
  return <div className="rv-line">{links.map((r, i) =>
    <button key={r.id} className="rv-link" onClick={() => show(r)}>
      <Focus size={16}/>Show evidence · {report.images.find(img => img.id === r.image_id)?.panel}
      {links.length > 1 ? ' ' + (i+1) : ''}
    </button>)}</div>
}

function Candidate({ field, report, show }: { field: Field; report: Snapshot; show: Show }) {
  const selectedRules = report.pack.rules.filter(r => r.inputs.includes(field.key) && report.checks.some(c => c.id === r.id))
  const threshold = selectedRules.length ? Math.max(...selectedRules.map(r => r.threshold ?? report.pack.threshold)) : report.pack.threshold
  const concern = field.issue || (field.source === 'reviewer' ? '' : field.confidence == null ? 'No confidence score available.' :
    field.confidence < threshold ? 'Below the confidence threshold of ' + threshold + '.' : '')
  return <div className="rv-ladder">
    <div className="rv-spread">
      <strong>{fieldValue(field)}</strong>
      <span className="rv-meta">{field.source === 'reviewer' ? 'Reviewer correction' : 'OCR'} · {confidence(field.confidence)}</span>
    </div>
    <p className="rv-quote">{field.raw || 'Raw reading unavailable'}</p>
    {concern && <p className="rv-line rv-meta"><AlertCircle size={15}/>{concern}</p>}
    <Evidence ids={field.region_ids} report={report} show={show} />
  </div>
}

function Checks({ report, show }: { report: Snapshot; show: Show }) {
  const [filter, setFilter] = useState(false)
  const visible = report.checks.filter(c => !filter || c.outcome === 'Unverified')
  return <div className="rv-ladder">
    <div className="rv-spread">
      <h2>Checkpoints</h2>
      <div className="rv-tabs" role="group" aria-label="Filter checkpoints">
        <button aria-pressed={!filter} onClick={() => setFilter(false)}>All</button>
        <button aria-pressed={filter} onClick={() => setFilter(true)}>Needs review</button>
      </div>
    </div>
    <div className="card rv-flat rv-list">
      {visible.map(c => <details key={c.id}>
        <summary>
          <span className="rv-grow">{c.title}<small>{c.id} · {c.severity}</small></span>
          <Outcome value={c.outcome}/><ChevronDown/>
        </summary>
        <div className="rv-ladder">
          <p>{c.reason}</p>
          {c.correction && <div className="rv-tint"><b>Next step</b><p>{c.correction}</p></div>}
          {c.inputs.map((f,i) => <div className="rv-tint" key={i}>
            <div className="rv-meta">{f.label}</div>
            <Candidate field={f} report={report} show={show}/>
          </div>)}
          {!c.inputs.length && <Evidence ids={c.region_ids} report={report} show={show} />}
          <dl className="rv-dl">
            <dt>Applicability</dt><dd>{c.applicability}</dd>
            <dt>Condition</dt><dd>{c.condition}</dd>
            <dt>Confidence</dt><dd>{confidence(c.confidence)} · minimum {c.threshold ?? report.pack.rules.find(r=>r.id===c.id)?.threshold ?? report.pack.threshold}</dd>
            <dt>Source</dt><dd>{c.source} · {c.clause}</dd>
          </dl>
        </div>
      </details>)}
      {!visible.length && <p className="rv-meta">{filter ? 'No unresolved checks in this report.' : 'No applicable checks'}</p>}
    </div>
    {report.exclusions.length > 0 && <details className="card">
      <summary>Excluded checks ({report.exclusions.length})</summary>
      {report.exclusions.map(e => <div key={e.id}><b>{e.title}</b><p className="rv-meta">{e.reason}</p></div>)}
    </details>}
  </div>
}

function Fields({ report, show, selected }: { report: Snapshot; show: Show; selected: Region | null }) {
  const linked = report.fields.filter(f => selected && f.region_ids.includes(selected.id))
  const groups = new Map<string, Field[]>()
  for (const f of report.fields) groups.set(f.key, [...(groups.get(f.key) ?? []), f])
  const keys = Array.from(groups.keys())
  return <div className="rv-ladder">
    <div className="rv-spread"><h2>Extracted fields</h2><span className="rv-meta">{keys.length} detected</span></div>
    {selected && !linked.length && <div className="rv-tint">No extracted field links to this region.</div>}
    <div className="card rv-flat rv-list">
      {!keys.length && <p className="rv-meta">No fields could be read. Try a clearer photo of the full panel.</p>}
      {keys.sort((a,b) => Number(linked.some(f=>f.key===b)) - Number(linked.some(f=>f.key===a))).map(key => {
        const fields = groups.get(key)!
        return <details key={key} open={linked.some(f=>f.key===key)}>
          <summary>
            <span className="rv-grow">{fields[0].label}
              <small>{fields.length > 1 ? fields.length + ' candidates' : fieldValue(fields[0])}</small>
            </span>
            {(fields.length > 1 || fields.some(f=>f.issue)) && <span className="rv-tag" data-state="warning"><TriangleAlert size={13}/>Check</span>}
            <ChevronDown/>
          </summary>
          <div className="rv-ladder">
            {fields.map((f,i)=><div className="rv-tint" key={i}><Candidate field={f} report={report} show={show}/></div>)}
          </div>
        </details>
      })}
    </div>
    <p className="rv-meta">Only selected declarations are screened. Other readings, including ingredient and licence text, are evidence only. Licence validity has not been checked.</p>
    {report.regions.length > 0 && <details className="card">
      <summary>All recognised lines ({report.regions.length})</summary>
      <div className="rv-ladder">{report.regions.map(r=><div key={r.id}>
        <p>{r.text}</p>
        <Evidence ids={[r.id]} report={report} show={show}/>
      </div>)}</div>
    </details>}
  </div>
}

function Codes({ report, show }: { report: Snapshot; show: Show }) {
  return <div className="rv-ladder">
    <h2>Code comparisons</h2>
    <p className="rv-meta">Sandbox catalogue only. Reading a code does not verify product identity. QR contents are displayed as plain text.</p>
    {!report.codes.length && <p className="card rv-meta">No readable barcode or QR code on these panels.</p>}
    {report.codes.map((c,i)=><article key={i} className="card rv-ladder">
      <div className="rv-spread"><strong>{c.format}</strong><span className="rv-tag" data-state={c.identity === 'Discrepancy' ? 'warning' : 'info'}><Info size={14}/>{c.identity}</span></div>
      <p className="rv-quote">{c.code}</p>
      <p>{c.details}</p>
      <dl className="rv-dl">
        <dt>Format check</dt><dd>{c.valid == null ? 'Unavailable' : c.valid ? 'Valid' : 'Invalid'}</dd>
        <dt>Source</dt><dd>{c.source || 'No match'}</dd>
        {c.retrieved_at && <><dt>Retrieved</dt><dd>{c.retrieved_at}</dd></>}
      </dl>
      {c.box && <button className="rv-link" onClick={() => show(codeRegion(c,i))}><Focus size={16}/>Show evidence</button>}
    </article>)}
  </div>
}

function Exports({ id }: { id: string }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  async function download(format: 'pdf' | 'json') {
    setError('')
    setBusy(format)
    try {
      const response = await fetch('/api/analyses/' + encodeURIComponent(id) + '/report.' + format,
        { headers: { 'X-LabelSure':'1' }, cache:'no-store' })
      if (!response.ok || !response.headers.get('content-type')?.includes('application/' + format)) throw new Error()
      const blob = await response.blob()
      if (!blob.size) throw new Error()
      const anchor = document.createElement('a')
      anchor.href = URL.createObjectURL(blob)
      anchor.download = 'LabelSure-' + id + '.' + format
      anchor.click()
      window.setTimeout(() => URL.revokeObjectURL(anchor.href), 60000)
    } catch {
      setError('Could not download ' + format.toUpperCase() + '. Check your connection and retry. Your saved report is unchanged.')
    } finally {
      setBusy('')
    }
  }
  return <div className="rv-actions">
    <button className="btn primary" disabled={!!busy} onClick={() => download('pdf')}><Download size={17}/>{busy === 'pdf' ? 'Preparing…' : 'Download PDF'}</button>
    <button className="btn" disabled={!!busy} onClick={() => download('json')}><FileJson size={17}/>{busy === 'json' ? 'Preparing…' : 'JSON'}</button>
    {error && <span className="error" role="alert">{error}</span>}
  </div>
}

function Summary({ report, analysis, go }: { report: Snapshot; analysis: Analysis; go: Props["go"] }) {
  const c = report.context
  const rev = report.revision
  const children: {id:string; name:string}[] = analysis.children || []
  return <section aria-label="Screening result" className="card rv-ladder">
    <div className="rv-spread">
      <div className="rv-line">
        <Outcome value={report.outcome} large/>
        {(report.needs_review || analysis.needs_review) && <span className="rv-tag" data-state="warning"><Flag size={14}/>Needs review</span>}
      </div>
      <div className="rv-counts">
        {results.map(name => <span key={name}><b>{report.counts[name]}</b><Outcome value={name}/></span>)}
      </div>
    </div>
    <div className="rv-spread">
      <p><strong>Coverage</strong> · {report.coverage.checked} checked · {report.coverage.unresolved} unresolved · {report.exclusions.length} excluded</p>
      <p className="rv-meta">Flagged checkpoints · {report.severity_counts.blocking} blocking · {report.severity_counts.advisory} advisory</p>
    </div>
    {report.notices.map((notice,i)=><p className="rv-tint rv-line" key={i}><Info size={16}/>{notice}</p>)}
    <div className="rv-separate rv-spread">
      <span className="rv-demo rv-line"><ShieldAlert size={15}/>{DEMO}</span>
      <span className="rv-meta">Rule set v{report.version} · {c.category} · {c.origin} · {stamp(report.completed_at)}</span>
    </div>
    <p className="rv-meta">{DISCLAIMER}</p>
    <details>
      <summary>Scope and history</summary>
      <div className="rv-ladder">
        <dl className="rv-dl">
          <dt>Analysis ID</dt><dd>{report.id}</dd>
          <dt>Started</dt><dd>{stamp(report.created_at)}</dd>
          <dt>Scope</dt><dd>{report.pack.rules.map(r=>r.id).join(' · ')}</dd>
          <dt>Context supplied</dt><dd>{[c.category,c.origin,c.jurisdiction,c.region,c.date].filter(Boolean).join(' · ')}</dd>
          <dt>Exception</dt><dd>{c.exception || 'None recorded'}</dd>
          <dt>OCR engines</dt><dd>{report.engines.join(' · ') || 'Unavailable'}</dd>
          <dt>Confidence</dt><dd>Minimum {report.pack.threshold} unless overridden per check. OCR confidence measures recognition only.</dd>
        </dl>
        {!children.length && !report.parent_id && <p className="rv-meta">No linked analyses.</p>}
        {report.parent_id && <button className="rv-link" onClick={() => go('analysis', report.parent_id!)}><ArrowLeft size={15}/>Original report · {report.parent_id}</button>}
        {children.map(child => <button key={child.id} className="rv-link" onClick={()=>go('analysis',child.id)}>
          <ArrowRight size={15}/>Linked analysis · {child.name} · {child.id}
        </button>)}
      </div>
    </details>
    {rev && <div className="rv-tint">
      <div className="rv-spread">
        <strong>Accepted correction · {rev.after.label}</strong>
        {report.parent_id && <button className="rv-link" onClick={() => go('analysis', report.parent_id!)}>View original report<ArrowRight size={15}/></button>}
      </div>
      <div className="rv-line"><del>{rev.before.map(fieldValue).join(' / ') || 'No reading'}</del><ArrowRight size={14}/><ins>{fieldValue(rev.after)}</ins></div>
      <p className="rv-meta">{rev.actor} · {rev.reason}</p>
    </div>}
  </section>
}

export default function Report({ analysis, user, go, refresh }: Props) {
  const report: Snapshot = analysis.snapshot
  const [tab, setTab] = useState('Checks')
  const [panel, setPanel] = useState(report.images[0]?.id)
  const [selected, setSelected] = useState<Region | null>(null)
  const viewer = useRef<HTMLDivElement>(null)
  const tools = useRef<HTMLDivElement>(null)
  const editable = analysis.kind !== 'complaint' && ['manufacturer','inspector'].includes(user.role)
  const tabs = ['Checks', 'Fields', 'Codes', ...(editable ? ['Review'] : [])]
  function show(r: Region) {
    setSelected(r)
    setPanel(r.image_id)
    const image = viewer.current?.querySelector('.rv-viewer')
    if (image && (image.getBoundingClientRect().top < 0 || image.getBoundingClientRect().bottom > window.innerHeight)) {
      image.scrollIntoView({block:'start'})
    }
  }
  function inspect(r: Region) {
    setSelected(r)
    if (tab !== 'Review') setTab(r.id.startsWith('code-') ? 'Codes' : 'Fields')
    if (window.matchMedia('(min-width:961px)').matches) tools.current?.scrollIntoView({block:'nearest'})
  }
  return <div className="rv">
    <div className="rv-spread">
      <button className="rv-link" onClick={()=>go(analysis.kind === 'complaint' ? 'complaints' : 'home')}>
        <ArrowLeft size={16}/>{analysis.kind === 'complaint' ? 'Complaints' : 'Workspace'}
      </button>
      {editable && <button className="rv-link" onClick={()=>go('new',report.id)}><RotateCcw size={15}/>Linked rescan</button>}
    </div>
    <div className="rv-spread">
      <div><div className="rv-label">Screening report · {report.id}</div><h1>{report.name || 'Untitled analysis'}</h1></div>
      <Exports id={report.id}/>
    </div>
    <Summary report={report} analysis={analysis} go={go}/>
    <IndiaReport report={report} show={id=>{const r=report.regions.find(x=>x.id===id);if(r)show(r)}}/>
    <div className="rv-layout" ref={viewer}>
      <Viewer key={panel} report={report} panel={panel} selected={selected}
        setPanel={id => { setPanel(id); setSelected(null) }} inspect={inspect}/>
      <section aria-label="Inspection details" className="rv-ladder">
        <div ref={tools} className="rv-tabs rv-lift" role="group" aria-label="Inspection views">
          {tabs.map(t=><button key={t} aria-pressed={tab === t} onClick={()=>setTab(t)}>{t}</button>)}
        </div>
        {tab === 'Checks' && <Checks report={report} show={show}/>}
        {tab === 'Fields' && <Fields report={report} show={show} selected={selected}/>}
        {tab === 'Codes' && <Codes report={report} show={show}/>}
        {editable && <div hidden={tab !== 'Review'}>
          <ReviewPanel report={report} analysis={analysis} user={user} go={go} refresh={refresh} selected={selected} show={show}/>
        </div>}
      </section>
    </div>
    {editable && <aside className="card rv-spread">
      <div><h2 className="rv-line"><ScanLine size={18}/>Additional tools</h2>
        <p className="rv-meta">Separate from this screening result.</p>
      </div>
      <div className="rv-actions">
        <button className="btn" onClick={()=>go('nutrition', report.id)}><Soup size={17}/>Nutrition report</button>
        <button className="btn" onClick={()=>go('scale', report.id)}><Scale size={17}/>Scale simulator</button>
      </div>
    </aside>}
  </div>
}
