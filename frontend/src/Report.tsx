import {IndiaReport} from './India'
import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle, ArrowLeft, ArrowRight, BookOpen, Calendar, ChevronDown, CircleCheck,
  CircleHelp, CircleX, Download, FileJson, Flag, Focus, ImageOff, IndianRupee, Info,
  Minus, Package, Plus, RotateCcw, Scale, ScanLine, ShieldAlert, Soup, TriangleAlert
} from 'lucide-react'
import { apiUrl, DISCLAIMER, DEMO, type Analysis, type User, type go, type Field, type Region } from './api'
import { ReviewPanel } from './Review'
import { SandboxRunner } from './CompliancePanel'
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
  image_quality?: Record<string, { quality_score?: number; issues?: string[]; feedback?: string[]; suitable?: boolean }>
  multi_panel?: Record<string, any>
}
type Props = { user: User; analysis: Analysis; go: typeof go; refresh: () => void }
type Show = (region: Region) => void

const outcomeIcons = { Pass: CircleCheck, Fail: CircleX, Warning: TriangleAlert, Unverified: CircleHelp }
const outcomeLabels: Record<string, string> = {
  Pass: 'Passed', Fail: 'Failed', Warning: 'Needs review', Unverified: 'Unverified',
  'No applicable checks': 'Unverified'
}
const results: Result[] = ['Pass', 'Fail', 'Warning', 'Unverified']
const imagePath = (id: string) => apiUrl('/images/' + encodeURIComponent(id))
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
  if (failed) return null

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

type FindingItem = {
  id: string
  title: string
  outcome: Result
  value: string
  message: string
  region?: Region
  panelName?: string
}

function buildGroupedFindings(report: Snapshot): Array<{
  key: string
  title: string
  Icon: typeof Package
  items: FindingItem[]
}> {
  const panelById = new Map(report.images.map(i => [i.id, i.panel]))
  const regionById = new Map(report.regions.map(r => [r.id, r]))
  const fieldsByKey = new Map<string, Field[]>()
  for (const f of report.fields) fieldsByKey.set(f.key, [...(fieldsByKey.get(f.key) ?? []), f])
  const checkById = new Map(report.checks.map(c => [c.id, c]))

  function regionFor(ids: string[]): { region?: Region; panelName?: string } {
    for (const id of ids) {
      const r = regionById.get(id)
      if (r) return { region: r, panelName: panelById.get(r.image_id) ?? 'Panel' }
    }
    return {}
  }

  function fieldFinding(key: string, label: string, missingMsg: string): FindingItem {
    const list = fieldsByKey.get(key) ?? []
    if (!list.length) {
      return { id: 'f-' + key, title: label, outcome: 'Unverified', value: missingMsg, message: 'Retake a closer photo of this declaration in even light.' }
    }
    const primary = list[0]
    const ev = regionFor(primary.region_ids)
    const hasConflict = list.length > 1 || list.some(f => !!f.issue)
    return {
      id: 'f-' + key,
      title: label,
      outcome: hasConflict ? 'Warning' : 'Unverified',
      value: list.length > 1 ? `${list.length} readings found` : fieldValue(primary),
      message: primary.issue || (list.length > 1 ? 'Multiple values were detected across panels. Verify the correct one.' : `Read from label (${primary.source === 'reviewer' ? 'reviewer correction' : 'OCR'}).`),
      ...ev
    }
  }

  function checkFinding(check: Check, fallbackLabel: string): FindingItem {
    const firstInput = check.inputs[0]
    const ev = regionFor(check.region_ids.length ? check.region_ids : firstInput?.region_ids ?? [])
    const value = check.outcome === 'Unverified' && !check.inputs.length
      ? `${fallbackLabel} could not be read`
      : check.inputs.length
        ? check.inputs.map(fieldValue).join(' · ')
        : check.outcome === 'Pass' ? 'Verified in demo check' : 'Needs closer photo'
    return {
      id: 'c-' + check.id,
      title: check.title,
      outcome: check.outcome,
      value,
      message: check.reason,
      ...ev
    }
  }

  // Group 1: Product details
  const productItems: FindingItem[] = []
  const productKeys: Array<[string, string, string]> = [
    ['product_name', 'Product name', 'Product name could not be read'],
    ['manufacturer', 'Manufacturer / packer', 'Manufacturer could not be read'],
    ['batch', 'Batch or lot', 'Batch number could not be read'],
    ['fssai', 'FSSAI licence', 'Licence number could not be read'],
    ['ingredients', 'Ingredients', 'Ingredients list could not be read'],
    ['consumer_contact', 'Consumer contact', 'Contact details could not be read'],
  ]
  for (const [key, label, missingMsg] of productKeys) {
    if (fieldsByKey.has(key) || key === 'product_name' || key === 'manufacturer') {
      productItems.push(fieldFinding(key, label, missingMsg))
    }
  }

  // Group 2: Price & quantity
  const priceQtyItems: FindingItem[] = []
  const qtyCheck = checkById.get('DEMO-QTY')
  priceQtyItems.push(qtyCheck ? checkFinding(qtyCheck, 'Net quantity') : fieldFinding('net_quantity', 'Net quantity', 'Net quantity could not be read'))
  const mrpCheck = checkById.get('DEMO-MRP')
  priceQtyItems.push(mrpCheck ? checkFinding(mrpCheck, 'MRP') : fieldFinding('mrp', 'MRP', 'MRP could not be read'))
  if (fieldsByKey.has('unit_price')) {
    priceQtyItems.push(fieldFinding('unit_price', 'Unit sale price', 'Unit price could not be read'))
  }

  // Group 3: Dates
  const dateItems: FindingItem[] = []
  const dateCheck = checkById.get('DEMO-DATE')
  if (dateCheck) {
    dateItems.push(checkFinding(dateCheck, 'Dates'))
  }
  const dateKeys: Array<[string, string, string]> = [
    ['manufacture_date', 'Manufacture date', 'Manufacture date could not be read'],
    ['packing_date', 'Packing date', 'Packing date could not be read'],
    ['best_before', 'Best before', 'Best before date could not be read'],
    ['use_by', 'Use by', 'Use by date could not be read'],
    ['import_date', 'Import date', 'Import date could not be read'],
  ]
  let anyDateField = false
  for (const [key, label, missingMsg] of dateKeys) {
    if (fieldsByKey.has(key)) {
      anyDateField = true
      dateItems.push(fieldFinding(key, label, missingMsg))
    }
  }
  if (!dateCheck && !anyDateField) {
    dateItems.push(fieldFinding('manufacture_date', 'Dates', 'Dates could not be read'))
  }

  return [
    { key: 'product', title: 'Product details', Icon: Package, items: productItems },
    { key: 'price', title: 'Price & quantity', Icon: IndianRupee, items: priceQtyItems },
    { key: 'dates', title: 'Dates', Icon: Calendar, items: dateItems },
  ]
}

function GroupedFindings({ report, editable, show }: { report: Snapshot; editable: boolean; show: Show }) {
  const groups = buildGroupedFindings(report)
  return <section aria-label="Grouped findings" className="rv-groups">
    {groups.map(({ key, title, Icon, items }) => {
      const attentionCount = items.filter(i => i.outcome === 'Fail' || i.outcome === 'Warning').length
      const unverifiedCount = items.filter(i => i.outcome === 'Unverified').length
      return <article className="card rv-group-card" key={key}>
        <div className="rv-group-head">
          <h2 className="rv-group-title"><Icon size={18}/>{title}</h2>
          <span className="rv-meta">
            {attentionCount > 0
              ? `${attentionCount} need attention`
              : unverifiedCount === items.length
                ? 'Unverified readings'
                : `${items.length} items`}
          </span>
        </div>
        <div>
          {items.map(item => <div className={`rv-finding${item.region ? '' : ' no-crop'}`} key={item.id}>
            <div className="rv-finding-main">
              <div className="rv-finding-top">
                <strong>{item.title}</strong>
                <Outcome value={item.outcome}/>
              </div>
              <div className="rv-finding-value">{item.value}</div>
              <p className="rv-finding-msg">{item.message}</p>
              <div className="rv-finding-actions">
                {item.region && <button type="button" className="rv-link" onClick={() => show(item.region!)}>
                  <Focus size={15}/> View evidence
                </button>}
                {editable && (item.outcome === 'Unverified' || item.outcome === 'Fail' || item.outcome === 'Warning') && (
                  <a className="rv-link" href={`#new/${encodeURIComponent(report.id)}`}>
                    <RotateCcw size={14}/> Retake photo
                  </a>
                )}
              </div>
            </div>
            {item.region && <EvidenceCrop
              region={item.region}
              panelName={item.panelName || 'Panel'}
              onClick={() => show(item.region!)}
            />}
          </div>)}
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
          {selected.raw_text && selected.raw_text !== selected.text && (
            <p className="rv-meta">Original OCR: {selected.raw_text}{selected.recovery?.method ? ` · Re-read via ${selected.recovery.method}` : ''}</p>
          )}
          {selected.recovery?.conflict && (
            <p className="rv-tag" data-state="warning"><TriangleAlert size={13}/>Conflicting OCR readings ({selected.recovery.candidate_text}) — verify on photo</p>
          )}
          {fields.length > 0 && <p>{fields.map(f => f.label + ' · ' + fieldValue(f)).join(' / ')}</p>}
          <p>
            Region confidence · {confidence(selected.confidence)}
            {selected.script && selected.script !== 'Unknown' ? ` · ${selected.script}` : ''}
            {selected.confidence != null && selected.confidence < report.pack.threshold ? ` (below ${report.pack.threshold} threshold)` : ''}
          </p>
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

const checkOrder: Record<Result, number> = { Fail: 0, Unverified: 1, Warning: 2, Pass: 3 }
const severityOrder: Record<string, number> = { blocking: 0, advisory: 1 }

function Checks({ report, show, guided, finish }: {
  report: Snapshot; show: Show; guided: boolean; finish: () => void
}) {
  const [step, setStep] = useState(0)
  const [filter, setFilter] = useState<'all' | 'fail' | 'review' | 'unverified'>('all')
  const visible = report.checks
    .filter(c => {
      if (guided) return true
      if (filter === 'fail') return c.outcome === 'Fail'
      if (filter === 'review') return c.outcome === 'Unverified' || c.outcome === 'Warning'
      if (filter === 'unverified') return c.outcome === 'Unverified'
      return true
    })
    .slice()
    .sort((a, b) => (checkOrder[a.outcome] - checkOrder[b.outcome]) || ((severityOrder[a.severity] ?? 2) - (severityOrder[b.severity] ?? 2)))
  const index = Math.min(step, Math.max(0, visible.length - 1))
  const displayed = guided ? visible.slice(index, index + 1) : visible
  return <div className="rv-ladder">
    {guided ? <section className="card rv-ladder" aria-label="Guided inspection">
      <div className="rv-spread">
        <h2 aria-live="polite">Check {index + 1} of {visible.length}</h2>
        <button className="rv-link" onClick={finish}>Exit walkthrough</button>
      </div>
      <div className="rv-actions">
        <button className="btn" disabled={index === 0} onClick={() => setStep(index - 1)}>Previous check</button>
        {index + 1 < visible.length
          ? <button className="btn" onClick={() => setStep(index + 1)}>Next check</button>
          : <button className="btn" onClick={finish}>Show all checks</button>}
      </div>
      <p className="rv-meta">Screening only. An unreadable declaration needs clearer evidence before a decision.</p>
    </section> : <div className="rv-spread">
      <h2>All checkpoints</h2>
      <div className="rv-tabs" role="group" aria-label="Filter checkpoints">
        <button type="button" aria-pressed={filter === 'all'} onClick={() => setFilter('all')}>All</button>
        <button type="button" aria-pressed={filter === 'fail'} onClick={() => setFilter('fail')}>Failed</button>
        <button type="button" aria-pressed={filter === 'review'} onClick={() => setFilter('review')}>Needs review</button>
        <button type="button" aria-pressed={filter === 'unverified'} onClick={() => setFilter('unverified')}>Unverified</button>
      </div>
    </div>}
    <div className="card rv-flat rv-list">
      {displayed.map(c => <details key={c.id} open={guided || undefined}>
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
      {!visible.length && <p className="rv-meta">{filter === 'all' ? 'No applicable checks' : 'No matching checks in this report.'}</p>}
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
            {(fields.length > 1 || fields.some(f=>f.issue || (f.confidence != null && f.confidence < report.pack.threshold))) && <span className="rv-tag" data-state="warning"><TriangleAlert size={13}/>Needs review</span>}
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
  const [retry, setRetry] = useState<'pdf' | 'json'>('pdf')
  async function download(format: 'pdf' | 'json') {
    setError('')
    setBusy(format)
    setRetry(format)
    try {
      const response = await fetch(apiUrl('/analyses/' + encodeURIComponent(id) + '/report.' + format),
        { headers: { 'X-LabelSure':'1' }, credentials: 'same-origin', cache:'no-store', signal: AbortSignal.timeout(35000) })
      if (response.status === 401) {
        window.dispatchEvent(new Event('session-expired'))
        throw new Error('Sign in again to download this report.')
      }
      if (!response.ok || !response.headers.get('content-type')?.includes('application/' + format)) {
        const body = await response.json().catch(() => null)
        throw new Error(typeof body?.detail === 'string' ? body.detail : 'Could not download ' + format.toUpperCase() + '. Check your connection and retry.')
      }
      const blob = await response.blob()
      if (!blob.size || (format === 'pdf' ? await blob.slice(0, 5).text() !== '%PDF-' : JSON.parse(await blob.text()).id !== id)) {
        throw new Error('The exported file was incomplete or invalid. Retry the download.')
      }
      const anchor = document.createElement('a')
      anchor.href = URL.createObjectURL(blob)
      anchor.download = 'LabelSure-' + id + '.' + format
      document.body.append(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(anchor.href), 60000)
    } catch (e) {
      setError(e instanceof Error && e.message && !['AbortError', 'TimeoutError'].includes(e.name) ? e.message : 'Could not download ' + format.toUpperCase() + '. Check your connection and retry.')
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
    {error && <div className="error rv-export-error" role="alert">{error} <button type="button" className="btn small" onClick={() => download(retry)}>Retry {retry.toUpperCase()}</button></div>}
  </div>
}

export default function Report({ analysis, user, go, refresh }: Props) {
  const report: Snapshot = analysis.snapshot
  const [tab, setTab] = useState('Checks')
  const [panel, setPanel] = useState(report.images[0]?.id)
  const [selected, setSelected] = useState<Region | null>(null)
  const viewer = useRef<HTMLDivElement>(null)
  const tools = useRef<HTMLDivElement>(null)
  const editable = analysis.kind !== 'complaint' && ['manufacturer','inspector'].includes(user.role)
  const tabs = ['Checks', 'Fields', 'Codes', ...(editable ? ['Review', 'Draft Sandbox'] : [])]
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
      <button className="rv-link" onClick={()=>go(analysis.kind === 'complaint' ? 'complaints' : 'home')}>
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

        {report.checks.length > 0 && <button type="button" className="btn" onClick={() => {
          setTab('Walkthrough')
          tools.current?.scrollIntoView({ block: 'start' })
        }}><Focus size={16}/>Walk through findings</button>}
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
              {report.image_quality && Object.keys(report.image_quality).length > 0 && <>
                <dt>Image quality</dt>
                <dd>{report.images.map(img => {
                  const q = report.image_quality?.[img.id]
                  if (!q) return null
                  const flags = q.issues?.length ? q.issues.join(', ') : 'clear'
                  return `${img.panel}: ${Math.round((q.quality_score ?? 0) * 100)}% (${flags})`
                }).filter(Boolean).join(' · ')}</dd>
              </>}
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
    <GroupedFindings report={report} editable={editable} show={show}/>

    {/* Full interactive panel viewer & detailed inspection tabs */}
    <div className="rv-layout" ref={viewer}>
      <Viewer key={panel} report={report} panel={panel} selected={selected}
        setPanel={id => { setPanel(id); setSelected(null) }} inspect={inspect}/>
      <section aria-label="Detailed inspection" className="rv-ladder">
        <div ref={tools} className="rv-tabs rv-lift" role="group" aria-label="Inspection views">
          {tabs.map(t=><button key={t} aria-pressed={tab === t} onClick={()=>setTab(t)}>{t}</button>)}
        </div>
        {(tab === 'Checks' || tab === 'Walkthrough') && <Checks key={report.id + tab}
          report={report} show={show} guided={tab === 'Walkthrough'} finish={() => setTab('Checks')}/>}
        {tab === 'Fields' && <Fields report={report} show={show} selected={selected}/>}
        {tab === 'Codes' && <Codes report={report} show={show}/>}
        {editable && <div hidden={tab !== 'Review'}>
          <ReviewPanel report={report} analysis={analysis} user={user} go={go} refresh={refresh} selected={selected} show={show}/>
        </div>}
        {editable && tab === 'Draft Sandbox' && <SandboxRunner analysisId={report.id}/>}
      </section>
    </div>

    {/* Visually separate draft regulatory guidance */}
    {(report as any).india && <aside className="rv-draft-guidance" aria-label="Draft regulatory guidance">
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
