import {IndiaReport} from './India'
import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle, ArrowLeft, ArrowRight, BookOpen, ChevronDown, CircleCheck,
  CircleHelp, CircleX, Download, FileJson, Flag, Focus, ImageOff, Info,
  Minus, Plus, RotateCcw, Scale, ScanLine, ShieldAlert, Soup, TriangleAlert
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
  india?: Array<{id:string; framework:string; clause:string; status:string; url:string; region_ids:string[]; field_keys?:string[]}>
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
const outcomeLabels: Record<string, string> = {
  Pass: 'Passed', Fail: 'Failed', Warning: 'Needs review', Unverified: 'Unverified',
  'No applicable checks': 'Unverified'
}
const results: Result[] = ['Pass', 'Fail', 'Warning', 'Unverified']
const imagePath = (id: string) => '/api/images/' + encodeURIComponent(id)
const stamp = (value: string) => new Date(value).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
const confidence = (value: number | null) => value == null ? 'Unavailable' : String(value)
const fieldValue = (f: Field) => f.unit === 'INR' ? '₹' + f.value : [f.value, f.unit].filter(Boolean).join(' ') || 'Could not be read'
const codeRegion = (c: Code, i: number): Region => ({
  id: 'code-' + i, image_id: c.image_id, box: c.box!, text: c.code, confidence: null
})

export function Outcome({ value, large = false }: { value: string; large?: boolean }) {
  const Icon = outcomeIcons[value as Result] ?? Info
  const state = value === 'No applicable checks' ? 'unverified' : value.toLowerCase()
  return <span className={large ? 'rv-tag rv-outcome' : 'rv-tag'} data-state={state}>
    <Icon size={large ? 16 : 14} />{outcomeLabels[value] ?? value}
  </span>
}

function actionSummary(report: Snapshot, needsReviewFlag: boolean): string {
  const reviewCount = report.counts.Warning + report.counts.Unverified
  if (report.counts.Fail > 0 && reviewCount > 0) {
    return `${report.counts.Fail} ${report.counts.Fail === 1 ? 'check' : 'checks'} failed · ${reviewCount} need review`
  }
  if (report.counts.Fail > 0) {
    return `${report.counts.Fail} ${report.counts.Fail === 1 ? 'check' : 'checks'} failed — review evidence`
  }
  if (reviewCount > 0) {
    return `${reviewCount} ${reviewCount === 1 ? 'check needs' : 'checks need'} review`
  }
  if (needsReviewFlag) return '1 item flagged for review'
  if (report.counts.Pass > 0) return `All ${report.counts.Pass} demo checks passed`
  return 'No applicable checks for this context'
}

/** Real clipped image crop preview computed from normalized region.box [x,y,w,h]. */
function EvidenceCrop({ region, panelName, onClick }: { region: Region; panelName: string; onClick: () => void }) {
  const [nat, setNat] = useState<{ w: number; h: number } | null>(null)
  const [failed, setFailed] = useState(false)
  if (failed) return <span role="status">Evidence image unavailable</span>

  const [bx, by, bw, bh] = region.box
  const padX = Math.max(0.04, bw * 0.14)
  const padY = Math.max(0.04, bh * 0.32)
  const vx = Math.max(0, bx - padX)
  const vy = Math.max(0, by - padY)
  const vw = Math.min(1 - vx, bw + padX * 2)
  const vh = Math.min(1 - vy, bh + padY * 2)

  // Aspect ratio of the cropped region inside a fixed 16:9 crop frame
  const cropW = nat ? vw * nat.w : vw
  const cropH = nat ? vh * nat.h : vh
  const boxScaleX = 100 / Math.max(0.05, vw)
  const boxScaleY = 100 / Math.max(0.05, vh)
  const ringLeft = ((bx - vx) / Math.max(0.05, vw)) * 100
  const ringTop = ((by - vy) / Math.max(0.05, vh)) * 100
  const ringW = (bw / Math.max(0.05, vw)) * 100
  const ringH = (bh / Math.max(0.05, vh)) * 100

  // Fit crop cleanly inside 16:9 window
  const frameRatio = 16 / 9
  const regionRatio = Math.max(0.25, cropW / Math.max(1, cropH))
  const isWider = regionRatio >= frameRatio
  const imgWidthPct = isWider ? boxScaleX : boxScaleX * (regionRatio / frameRatio)
  const imgHeightPct = isWider ? boxScaleY * (frameRatio / regionRatio) : boxScaleY
  const offsetX = isWider ? 0 : (100 - (100 * regionRatio) / frameRatio) / 2
  const offsetY = isWider ? (100 - (100 * frameRatio) / regionRatio) / 2 : 0

  return <button type="button" className="rv-crop" onClick={onClick} aria-label={`Inspect evidence crop on ${panelName}: ${region.text}`}>
    <div className="rv-crop-window">
      <img
        src={imagePath(region.image_id)}
        alt={`Crop of "${region.text}"`}
        onLoad={e => setNat({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
        onError={() => setFailed(true)}
        style={{
          width: `${imgWidthPct}%`,
          height: `${imgHeightPct}%`,
          left: `${offsetX - vx * imgWidthPct}%`,
          top: `${offsetY - vy * imgHeightPct}%`,
        }}
      />
      <span
        className="rv-crop-box-ring"
        style={{
          left: `${offsetX + ringLeft * (isWider ? 1 : regionRatio / frameRatio)}%`,
          top: `${offsetY + ringTop * (isWider ? frameRatio / regionRatio : 1)}%`,
          width: `${ringW * (isWider ? 1 : regionRatio / frameRatio)}%`,
          height: `${ringH * (isWider ? frameRatio / regionRatio : 1)}%`,
        }}
      />
    </div>
    <span className="rv-crop-cap"><span>{panelName} crop</span><span>Zoom ↗</span></span>
  </button>
}

function Gallery({report, show}: {report: Snapshot; show: Show}) {
  return <section aria-label="Evidence gallery" className="rv-ladder">
    <h2>Evidence gallery</h2>
    {!report.checks.length && <p>No applicable checks. Review the exclusions below.</p>}
    {report.checks.map(c => {
      const rule = report.pack.rules.find(r => r.id === c.id)
      const threshold = c.threshold ?? rule?.threshold ?? report.pack.threshold
      const regions = report.regions.filter(r => c.region_ids.includes(r.id))
      const references = report.india?.filter(ref=>ref.status!=='Excluded' &&
        (ref.field_keys?.some(key=>rule?.inputs.includes(key)) ?? ref.region_ids.some(id=>c.region_ids.includes(id))))
      return <article key={c.id} className="card rv-ladder">
        <div className="rv-spread"><h3>{c.title}</h3><Outcome value={c.outcome}/></div>
        <p className="rv-meta">{c.id} · DEMO v{report.version} · {c.source} · {c.clause} · No verified legal citation</p>
        <div className={'rv-finding' + (regions.length ? '' : ' no-crop')}>
          <div className="rv-ladder">
            <dl className="rv-dl">
              <dt>Extracted</dt><dd>
                {c.inputs.map((f,i)=><p key={i}>{f.label} · {fieldValue(f)} · {f.source==='reviewer' ? 'Inspector override' : 'Confidence '+confidence(f.confidence)+' / minimum '+threshold}</p>)}
                {rule?.inputs.filter(k=>!c.inputs.some(f=>f.key===k)).map(k=><p key={k}>{k.replaceAll('_',' ')} · No reading · minimum {threshold}</p>)}
              </dd>
              <dt>Expected</dt><dd>{c.condition}</dd>
              <dt>Why</dt><dd>{c.reason}</dd>
              <dt>Next step</dt><dd>{c.correction}</dd>
              {!!references?.length && <><dt>Draft references</dt><dd>
                {references.map(ref=><p key={ref.id}><a target="_blank" rel="noopener noreferrer" href={ref.url}>{ref.framework} · {ref.clause}</a> · {ref.status}</p>)}
              </dd></>}
            </dl>
            {!regions.length && <span className="rv-meta"><ImageOff size={14}/> No linked region</span>}
          </div>
          {!!regions.length && <div className="rv-ladder">
            {regions.map(r=><EvidenceCrop key={r.id} region={r} panelName={report.images.find(i=>i.id===r.image_id)?.panel || 'Panel'} onClick={()=>show(r)}/>)}
          </div>}
        </div>
      </article>
    })}
  </section>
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
  return <section className="card rv-flat rv-viewer rv-lift" aria-label="Full photo evidence viewer">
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
        </> : regions.length ? 'Select an outlined box to inspect the reading and linked fields.' : 'No text regions were detected on this panel.'}
      </div>
    </div>
  </section>
}

function Evidence({ ids, report, show }: { ids: string[]; report: Snapshot; show: Show }) {
  const links = report.regions.filter(r => ids.includes(r.id))
  if (!links.length) return <span className="rv-meta rv-line"><ImageOff size={14}/>No linked region</span>
  return <div className="rv-line">{links.map((r, i) =>
    <button key={r.id} className="rv-link" onClick={() => show(r)}>
      <Focus size={16}/>View evidence · {report.images.find(img => img.id === r.image_id)?.panel}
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
  const visible = report.checks.filter(c => !filter || c.outcome !== 'Pass')
  return <div className="rv-ladder">
    <div className="rv-spread">
      <h2>All checkpoints</h2>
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
            <dt>Confidence</dt><dd>{confidence(c.confidence)} · min {c.threshold ?? report.pack.rules.find(r=>r.id===c.id)?.threshold ?? report.pack.threshold}</dd>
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
            {(fields.length > 1 || fields.some(f=>f.issue)) && <span className="rv-tag" data-state="warning"><TriangleAlert size={13}/>Needs review</span>}
            <ChevronDown/>
          </summary>
          <div className="rv-ladder">
            {fields.map((f,i)=><div className="rv-tint" key={i}><Candidate field={f} report={report} show={show}/></div>)}
          </div>
        </details>
      })}
    </div>
    <p className="rv-meta">Only selected declarations are screened. Other readings are evidence only. Licence validity has not been checked.</p>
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
      {c.box && <button className="rv-link" onClick={() => show(codeRegion(c,i))}><Focus size={16}/>View evidence</button>}
    </article>)}
  </div>
}

function Exports({ id }: { id: string }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [retry,setRetry] = useState<'pdf'|'json'>('pdf')
  async function download(format: 'pdf' | 'json') {
    setError('')
    setBusy(format)
    setRetry(format)
    try {
      const response = await fetch('/api/analyses/' + encodeURIComponent(id) + '/report.' + format,
        { headers: { 'X-LabelSure':'1' }, cache:'no-store', signal:AbortSignal.timeout(35000) })
      if (!response.ok || !response.headers.get('content-type')?.includes('application/' + format)) throw new Error()
      const blob = await response.blob()
      if (!blob.size || (format==='pdf' ? await blob.slice(0,5).text()!=='%PDF-' : JSON.parse(await blob.text()).id!==id)) throw new Error()
      const anchor = document.createElement('a')
      anchor.href = URL.createObjectURL(blob)
      anchor.download = 'LabelSure-' + id + '.' + format
      document.body.append(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(anchor.href), 60000)
    } catch {
      setError('Could not download ' + format.toUpperCase() + '. Check your connection and retry.')
    } finally {
      setBusy('')
    }
  }
  return <div className="rv-actions">
    <button className="btn primary" disabled={!!busy} onClick={() => download('pdf')}>
      <Download size={17}/>{busy === 'pdf' ? 'Preparing PDF…' : 'Download PDF'}
    </button>
    <button className="btn" disabled={!!busy} onClick={() => download('json')}>
      <FileJson size={17}/>{busy === 'json' ? 'Preparing…' : 'JSON'}
    </button>
    {error && <div className="error rv-export-error" role="alert">{error} <button className="btn small" onClick={()=>download(retry)}>Retry {retry.toUpperCase()}</button></div>}
  </div>
}

export default function Report({ analysis, user, go, refresh }: Props) {
  const report: Snapshot = analysis.snapshot
  const [tab, setTab] = useState('Checks')
  const [panel, setPanel] = useState(report.images[0]?.id)
  const [selected, setSelected] = useState<Region | null>(null)
  const viewer = useRef<HTMLDivElement>(null)
  const tools = useRef<HTMLDivElement>(null)
  const editable = analysis.kind !== 'complaint' && ['manufacturer','msme','inspector'].includes(user.role)
  const tabs = ['Checks', 'Fields', 'Codes', ...(editable ? ['Review'] : [])]
  const c = report.context
  const rev = report.revision
  const children: {id:string; name:string}[] = analysis.children || []
  const activeImage = report.images.find(i => i.id === panel) || report.images[0]

  function show(r: Region) {
    setSelected(r)
    setPanel(r.image_id)
    const image = viewer.current?.querySelector('.rv-viewer')
    if (image) image.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
  function inspect(r: Region) {
    setSelected(r)
    if (tab !== 'Review') setTab(r.id.startsWith('code-') ? 'Codes' : 'Fields')
    if (window.matchMedia('(min-width:961px)').matches) tools.current?.scrollIntoView({block:'nearest'})
  }

  return <div className="rv">
    <div className="rv-spread">
      <button className="rv-link" onClick={()=>go(analysis.kind === 'complaint' ? 'complaints' : 'workspace')}>
        <ArrowLeft size={16}/>{analysis.kind === 'complaint' ? 'Scan & complaints' : 'Workspace'}
      </button>
      {editable && <button className="rv-link" onClick={()=>go('new',report.id)}><RotateCcw size={15}/>Retake / rescan</button>}
    </div>

    {/* Package photo header + actionable summary + prominent PDF download */}
    <section className="card rv-hero-card" aria-label="Scan summary">
      <div className="rv-hero-media">
        {activeImage ? <button type="button" className="rv-hero-photo" onClick={() => viewer.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })} aria-label="Jump to full photo viewer">
          <img src={imagePath(activeImage.id)} alt={`${activeImage.panel} panel of ${report.name || 'package'}`} />
        </button> : <div className="rv-hero-photo"><ImageOff size={24} className="muted"/></div>}
        {report.images.length > 1 && <div className="rv-filmstrip">
          {report.images.map(img => <button key={img.id} type="button" aria-pressed={panel === img.id} onClick={() => setPanel(img.id)}>
            <img src={imagePath(img.id)} alt="" />{img.panel}
          </button>)}
        </div>}
      </div>

      <div className="rv-hero-body">
        <div className="rv-spread">
          <div>
            <div className="rv-label">Screening report · {report.id}</div>
            <h1 className="rv-hero-headline">{report.name || 'Untitled package'}</h1>
          </div>
          <div className="rv-line">
            <Outcome value={report.outcome} large/>
            {(report.needs_review || analysis.needs_review) && report.outcome !== 'Warning' && (
              <span className="rv-tag" data-state="warning"><Flag size={14}/>Needs review</span>
            )}
          </div>
        </div>

        <p className="rv-hero-summary-line">{actionSummary(report, !!(report.needs_review || analysis.needs_review))}</p>

        <div className="rv-counts">
          {results.map(name => <span key={name}><b>{report.counts[name]}</b><Outcome value={name}/></span>)}
        </div>

        <Exports id={report.id}/>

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
              <dt>Coverage</dt><dd>{report.coverage.checked} checked · {report.coverage.unresolved} unresolved · {report.exclusions.length} excluded</dd>
              <dt>Context</dt><dd>{[c.category,c.origin,c.jurisdiction,c.region,c.date].filter(Boolean).join(' · ')}</dd>
              <dt>Exception</dt><dd>{c.exception || 'None recorded'}</dd>
              <dt>OCR engines</dt><dd>{report.engines.join(' · ') || 'Unavailable'}</dd>
              <dt>Confidence</dt><dd>Minimum {report.pack.threshold} unless overridden per check.</dd>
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
      </div>
    </section>

    {/* Grouped findings with image crop previews beside (desktop) / below (mobile) */}
    <Gallery report={report} show={show}/>

    {/* Full interactive panel viewer & detailed inspection tabs */}
    <div className="rv-layout" ref={viewer}>
      <Viewer key={panel} report={report} panel={panel} selected={selected}
        setPanel={id => { setPanel(id); setSelected(null) }} inspect={inspect}/>
      <section aria-label="Detailed inspection" className="rv-ladder">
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

    {/* Visually separate draft regulatory guidance */}
    {report.india && <aside className="rv-draft-guidance" aria-label="Draft regulatory guidance">
      <div className="rv-draft-guidance-head">
        <span className="rv-line"><strong><BookOpen size={16} style={{verticalAlign:'-3px',marginRight:6}}/>Draft regulatory guidance</strong></span>
        <span className="rv-meta">Reference only — separate from screening checks above</span>
      </div>
      <IndiaReport report={report} show={id=>{const r=report.regions.find(x=>x.id===id);if(r)show(r)}}/>
    </aside>}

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
