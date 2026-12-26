import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  AlertCircle, ArrowLeft, ArrowRight, CalendarClock, Camera, Check, ChevronDown, Clock,
  Files, FileJson, Image, Info, LockKeyhole, MessageSquareText, RefreshCw,
  Scale, ScanLine, ShieldCheck, Trash2, Upload, Utensils,
} from 'lucide-react'
import { CATEGORIES, ORIGINS, api, apiUrl, post, DISCLAIMER, DEMO, type go, type Region, type User } from './api'
import { CameraDialog } from './Intake'
import './special.css'

type Props = { user: User; go: typeof go; page: string; id?: string }
type Receipt = {
  id: string; product: string; status: string; created_at: string; issue: string
  analysis_id: string; processing: string; contact: string; region: string
  desk: string; next_steps: string[]; investigation: {status:string;at:string;note:string}[]
  possible_duplicate: string | null; history: {status: string; at: string; note: string}[]
}
type ReceiptList = {items: Receipt[]; more: boolean}
type Line = {
  label: string; value: string | null; unit: string | null; issue: string
  normalized?: string | null; calculation?: string | null
  candidates: {region: Region}[]
}
type Header = {name: string; analysis_id: string; completed_at: string; version: number; mode: string}
type NutritionReport = Header & {
  serving: Line; basis: Line; per: string | null; issue: string; nutrients: Line[]; threshold: number
}
type Reading = {
  id: string; instrument: string; unit: string; gross: string; tare: string; net: string
  declared: string | null; sampling: string; recorded_at: string; calibration: string
  calibrated_until: string | null; comparison: string | null; reason: string
}
type History = Header & {readings: Reading[]}

const stamp = (iso: string) => new Date(iso).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })
const message = (e: unknown) => e instanceof Error ? e.message : 'Check your connection and try again.'
const resultLink = (page: string, id: string) => page + '/' + encodeURIComponent(id)

function useData<T>(path: string) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const [cycle, refresh] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    api<T>(path, {signal: controller.signal})
      .then(result => { if (!controller.signal.aborted) setData(result) })
      .catch(err => { if (!controller.signal.aborted) setError(message(err)) })
    return () => controller.abort()
  }, [path, cycle])
  const reload = useCallback(() => refresh(value => value + 1), [])
  const notice = error
    ? <div role="alert" className="error spread"><span>{error}</span>
      <button className="btn small" onClick={reload}><RefreshCw size={15}/>Retry</button></div>
    : !data ? <div role="status" className="muted">Loading…</div> : null
  return {data, setData, reload, notice}
}

function PrivateForm({saved, demo}: {saved: (r: Receipt) => void; demo: boolean}) {
  const regions = useData<string[]>('regions')
  const [contact, setContact] = useState(false)
  const [region, setRegion] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [files, setFiles] = useState<Array<{file: File; url: string; panel: string}>>([])
  const [cameraPanel, setCameraPanel] = useState<string | null>(null)
  const [key] = useState(() => Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-'))
  const slotNames = ['Front', 'Back', 'Side']

  useEffect(() => () => { files.forEach(item => URL.revokeObjectURL(item.url)) }, [files])

  function addPhotos(incoming: File[], preferredPanel?: string) {
    setError('')
    const next = [...files]
    for (let i = 0; i < incoming.length; i++) {
      const file = incoming[i]
      if (!['image/png', 'image/jpeg'].includes(file.type)) {
        setError('Use JPEG or PNG image files.')
        return
      }
      if (file.size > 10 * 1024 * 1024) {
        setError('Each photo must be 10 MiB or smaller.')
        return
      }
      const panel = preferredPanel && i === 0
        ? preferredPanel
        : slotNames.find(name => !next.some(item => item.panel === name)) || 'Other'
      const existingIdx = preferredPanel && i === 0 ? next.findIndex(item => item.panel === preferredPanel) : -1
      const entry = { file, url: URL.createObjectURL(file), panel }
      if (existingIdx >= 0) {
        URL.revokeObjectURL(next[existingIdx].url)
        next[existingIdx] = entry
      } else {
        if (next.length >= 6) {
          URL.revokeObjectURL(entry.url)
          setError('Choose up to six photos for one product.')
          return
        }
        next.push(entry)
      }
    }
    setFiles(next)
  }

  function removePhoto(index: number) {
    setFiles(old => {
      const target = old[index]
      if (target) URL.revokeObjectURL(target.url)
      return old.filter((_, i) => i !== index)
    })
  }

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!files.length) {
      setError('Add at least one package photo (Front or Back) before scanning.')
      return
    }
    const body = new FormData(event.currentTarget)
    body.delete('images')
    for (const item of files) body.append('images', item.file)
    body.set('request_id', key)
    setError('')
    setBusy(true)
    try {
      saved(await post<Receipt>('complaints', body))
    } catch (e) {
      setError(message(e))
      setBusy(false)
    }
  }

  return <>
    <form className="card stack" onSubmit={send}>
      <div className="spread">
        <h2 className="row"><ScanLine size={19}/>Scan a label & file receipt</h2>
        <small className="muted">{files.length} / 6 photos</small>
      </div>
      {demo
        ? <div className="notice row"><Info size={16}/>Shared demo account. Use sample photos and fictional details only.</div>
        : <p className="muted">Only your account and the assigned inspector can view the receipt and photos.</p>}

      <div className="capture-actions-bar">
        <button type="button" className="btn primary" onClick={() => setCameraPanel(slotNames.find(n => !files.some(f => f.panel === n)) || 'Front')}>
          <Camera size={17}/> Take photo
        </button>
        <label className="btn picker">
          <Upload size={17}/> Upload photos
          <input type="file" accept="image/png,image/jpeg" multiple aria-label="Upload label photos"
            onChange={e => { addPhotos(Array.from(e.target.files || [])); e.target.value = '' }}/>
        </label>
      </div>

      <div className="slot-grid">
        {slotNames.map(panel => {
          const idx = files.findIndex(item => item.panel === panel)
          const item = idx >= 0 ? files[idx] : undefined
          return <div key={panel} className={`slot-card${item ? ' filled' : ''}`}>
            <div className="slot-head">
              <span className="slot-title">{panel}</span>
              <span className={item ? 'slot-tag done' : 'slot-tag'}>{item ? 'Added' : panel === 'Side' ? 'Optional' : 'Recommended'}</span>
            </div>
            {item ? <>
              <div className="slot-thumb-box">
                <img src={item.url} alt={`${panel} panel`} style={{width:'100%',height:'100%',objectFit:'contain'}}/>
              </div>
              <span className="slot-meta">{item.file.name}</span>
              <div className="slot-controls">
                <label className="btn small picker">Replace
                  <input type="file" accept="image/png,image/jpeg" onChange={e => { if (e.target.files?.[0]) addPhotos([e.target.files[0]], panel); e.target.value = '' }}/>
                </label>
                <button type="button" className="icon-btn" aria-label={`Remove ${panel} photo`} onClick={() => removePhoto(idx)}><Trash2 size={15}/></button>
              </div>
            </> : <>
              <div className="slot-empty">
                <Image size={22}/>
                <span>{panel === 'Front' ? 'Name & net qty' : panel === 'Back' ? 'MRP & dates' : 'Barcode / extra'}</span>
              </div>
              <div className="slot-btn-row">
                <button type="button" className="btn" onClick={() => setCameraPanel(panel)}><Camera/> Take</button>
                <label className="btn picker"><Upload/> Upload
                  <input type="file" accept="image/png,image/jpeg" onChange={e => { if (e.target.files?.[0]) addPhotos([e.target.files[0]], panel); e.target.value = '' }}/>
                </label>
              </div>
            </>}
          </div>
        })}
      </div>

      <small className="muted">Tip: Keep the label flat in even light to avoid glare. JPEG or PNG · up to 10 MiB and 25 MP each.</small>

      <label>Product name<input name="product" required maxLength={100} placeholder="As printed on the pack" /></label>
      <details className="stack">
        <summary>Package details (optional)</summary>
        <label>Package type<select name="package_type">{['Unknown','Retail','Wholesale','Industrial','Institutional'].map(v=><option key={v}>{v}</option>)}</select></label>
        <label>Product category<select name="category" defaultValue="Unknown">{CATEGORIES.map(v=><option key={v}>{v}</option>)}</select></label>
        <label>Origin<select name="origin" defaultValue="unknown">{ORIGINS.map(v=><option key={v}>{v}</option>)}</select></label>
        <label>Sales channel<select name="sales_channel"><option value="unknown">Unknown</option><option value="offline">In store</option><option value="online">Online</option></select></label>
        <label>Claimed exception<input name="claimed_exception" maxLength={120}/></label>
      </details>
      <label>What looks wrong?<textarea name="issue" required rows={3} maxLength={1000}
        placeholder="Describe what you saw and where it appears on the pack." /></label>
      <div className="sp-options">
        <label className="sp-check"><input type="checkbox" name="contact_consent" checked={contact}
          onChange={e => setContact(e.target.checked)}/>Share my contact with the inspector</label>
        {contact && <label>Email or phone<input name="contact" maxLength={140} required /></label>}
        <label className="sp-check"><input type="checkbox" name="location_consent" checked={region}
          onChange={e => setRegion(e.target.checked)}/>Share my state or union territory for routing</label>
        {region && <>{regions.notice}<label>State or union territory of purchase<select name="region" defaultValue="" required>
          <option value="" disabled>Select an area</option>
          {regions.data?.map(name => <option key={name}>{name}</option>)}
        </select></label></>}
        <small className="muted">No GPS coordinates are collected. No complaint is forwarded to authorities.</small>
      </div>
      <label className="sp-check"><input name="demo" type="checkbox" value="true" required/>Run a demonstration scan on my photos</label>
      <small className="muted">{DEMO}. {DISCLAIMER}</small>
      {error && <div className="error" role="alert">{error}</div>}
      <button className="btn primary" disabled={busy || !files.length}>{busy ? 'Scanning & saving…' : 'Scan label & submit'}<ArrowRight size={17}/></button>
    </form>
    {cameraPanel && <CameraDialog
      panelLabel={cameraPanel}
      close={() => setCameraPanel(null)}
      accept={file => { setCameraPanel(null); addPhotos([file], cameraPanel) }}
      uploadFallback={incoming => addPhotos(incoming, cameraPanel)}
    />}
  </>
}

function CompareReceipt({id}: {id: string}) {
  const {data,notice} = useData<Receipt>('complaints/' + encodeURIComponent(id))
  return <div className="notice">
    <strong className="row"><Files size={16}/>Matching photos</strong>
    <small>Check the earlier issue before marking a duplicate.</small>
    {notice}
    {data && <div>
      <small>Receipt {data.id} · {stamp(data.created_at)}</small>
      <p>{data.product} · {data.issue}</p>
      <a href={'#analysis/' + data.analysis_id}>Open earlier scan</a>
    </div>}
  </div>
}

type Change = Receipt | {id:string;transferred:true}

function Triage({receipt, saved}: {receipt: Receipt; saved: (r: Change) => void}) {
  const [status, setStatus] = useState(receipt.next_steps[0])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const body = Object.fromEntries(new FormData(event.currentTarget))
    setError('')
    setBusy(true)
    try {
      saved(await post<Change>('complaints/' + receipt.id + '/triage', {...body, revision: receipt.history.length}))
    } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  return <form className="stack sp-inset" onSubmit={submit}>
    {receipt.possible_duplicate && <CompareReceipt id={receipt.possible_duplicate}/>}
    <label>Review status<select name="status" value={status} onChange={e => setStatus(e.target.value)}>
      {receipt.next_steps.map(step => <option key={step}>{step}</option>)}
    </select></label>
    {status === 'Escalated' && <p className="notice">Internal escalation only. If a supervisor is configured, this receipt will move to their queue and leave yours. Otherwise the case stays here for follow-up.</p>}
    {status === 'Resolved' && <p className="notice">Explain the outcome and any next steps to the consumer. Resolution closes the receipt.</p>}
    {['Investigating','Escalated','Resolved'].includes(status) && <label>
      {status === 'Investigating' ? 'Evidence examined' : status === 'Escalated' ? 'Reason for escalation' : 'Resolution details'}
      <textarea name="investigation" required maxLength={1000} rows={3} placeholder="Internal notes for the assigned inspector only"/>
    </label>}
    <label>Note for the complainant<textarea name="note" required maxLength={500} rows={2} /></label>
    {error && <p className="error" role="alert">{error}</p>}
    <button className="btn primary" disabled={busy}><Check size={16}/>{busy ? 'Saving…' : 'Update receipt'}</button>
  </form>
}

function Complaints({user, go}: Props) {
  const officer = user.role === 'inspector'
  const [offset, setOffset] = useState(0)
  const [focus, setFocus] = useState('')
  const [creating, setCreating] = useState(true)
  const [feedback, setFeedback] = useState('')
  const {data, setData, reload, notice} = useData<ReceiptList>('complaints?limit=10&offset=' + offset)
  const pending = data?.items.some(r => ['queued', 'processing'].includes(r.processing))
  useEffect(() => {
    if (!pending) return
    const timer = setTimeout(reload, 3000)
    return () => clearTimeout(timer)
  }, [pending, reload, data])
  function submitted(r: Receipt) {
    setCreating(false)
    setOffset(0)
    setFocus(r.id)
    setFeedback('Complaint received. Keep your private receipt number ' + r.id + '.')
    setData({items: [r], more: false})
    reload()
  }
  function updated(r: Change) {
    if ('transferred' in r) {
      setData(undefined)
      setFeedback('Complaint transferred to an internal supervisor.')
      setFocus('')
      setOffset(0)
      reload()
      return
    }
    setData(prev => prev ? {...prev, items: prev.items.map(item => item.id === r.id ? r : item)} : prev)
    setFeedback('Receipt ' + r.id + ' updated.')
    setFocus(r.id)
  }
  return <>
    <div className="spread">
      <div><div className="eyebrow">{officer ? 'Assigned to you' : 'Consumer scanner'}</div>
        <h1>{officer ? 'Complaint review' : 'Scan a label'}</h1></div>
      {!officer && !creating && <button className="btn primary" onClick={() => { setCreating(true); setFeedback('') }}>
        <MessageSquareText size={18}/>New scan</button>}
    </div>
    <p className="muted">A suspected issue requires human review. A screening result cannot confirm a complaint.</p>
    {!officer && <details className="card">
      <summary>Consumer rights and help in India</summary>
      <div className="stack">
        <p>Consumers can ask for clear information on quantity, quality and price, raise a concern and seek redress. Other consumer rights cover safety, choice and awareness. See section 2(9) of the Consumer Protection Act, 2019.</p>
        <p>Keep the original pack, dated purchase receipt, seller details and clear photographs of all declarations. Explain the suspected issue and what remedy you seek. Avoid sharing payment details or identity documents here.</p>
        <p>For independent guidance, contact the National Consumer Helpline on 1915. To explore a formal complaint, consult the appropriate consumer commission or the e-Jagriti portal. Check current procedures and jurisdiction directly with the official service.</p>
        <div className="row">
          <a href="https://consumeraffairs.gov.in/pages/consumer-protection-acts" target="_blank" rel="noreferrer">Consumer Protection Act and updates ↗</a>
          <a href="https://consumerhelpline.gov.in/public/" target="_blank" rel="noreferrer">National Consumer Helpline ↗</a>
          <a href="https://e-jagriti.gov.in/" target="_blank" rel="noreferrer">e-Jagriti ↗</a>
        </div>
        <small>These links open official sites. LabelSure does not send your complaint to them. This general information does not replace legal advice.</small>
      </div>
    </details>}
    {feedback && <div className="notice row" role="status"><ShieldCheck size={18}/>{feedback}</div>}
    <div className={!officer && creating ? 'sp-two' : ''}>
      {!officer && creating && <PrivateForm saved={submitted} demo={user.email.endsWith('@demo.invalid')}/>}
      <section className="card stack">
        <div className="spread"><h2>{officer ? 'Triage queue' : 'Private receipts'}</h2>
          <button className="btn small" onClick={reload}><RefreshCw size={15}/>Refresh</button></div>
        {notice}
        {data && !data.items.length && <div className="sp-empty"><LockKeyhole />
          <p>{officer ? 'No complaints have been assigned to you.' : 'Your first receipt will appear here. Return to track status and read inspector notes.'}</p></div>}
        {data?.items.map(r => <details key={r.id} open={focus === r.id} className="sp-receipt"
          onToggle={e => { if (e.currentTarget.open) setFocus(r.id); else setFocus(old => old === r.id ? '' : old) }}>
          <summary className="spread"><span><strong>{r.product}</strong><small>{stamp(r.created_at)}</small></span>
            <span className="row"><span className="badge"><Clock size={14}/>{r.status}</span><ChevronDown size={16}/></span>
          </summary>
          <div className="stack sp-body">
            <small className="muted">Receipt {r.id} · {r.desk}</small>
            <p>{r.issue}</p>
            {(r.contact || r.region) && <div className="sp-inset">
              {r.contact && <p><strong>Contact</strong> · {r.contact}</p>}
              {r.region && <p><strong>Region</strong> · {r.region}</p>}
            </div>}
            <div className="spread"><span className="row"><Image size={16}/>Scan {r.processing}</span>
              <button className="btn small" onClick={() => go('analysis', r.analysis_id)}>View scan<ArrowRight size={15}/></button></div>
            <ol className="sp-timeline">{r.history.map((entry,i) => <li key={i}>
              <small>{entry.status} · {stamp(entry.at)}</small>{entry.note}
            </li>)}</ol>
            {officer && r.investigation.length > 0 && <details className="sp-inset">
              <summary>Internal investigation notes</summary>
              <ol className="sp-timeline">{r.investigation.map((entry,i) => <li key={i}>
                <small>{entry.status} · {stamp(entry.at)}</small>{entry.note}
              </li>)}</ol>
            </details>}
            {officer && focus === r.id && r.next_steps.length > 0 &&
              <Triage key={r.history.length} receipt={r} saved={updated}/>}
          </div>
        </details>)}
        {(offset > 0 || data?.more) && <div className="spread">
          <button className="btn small" disabled={!offset} onClick={() => setOffset(offset-10)}>Previous</button>
          <span>Page {offset/10+1}</span>
          <button className="btn small" disabled={!data?.more} onClick={() => setOffset(offset+10)}>Next</button>
        </div>}
      </section>
    </div>
  </>
}

function Evidence({row}: {row: Line}) {
  if (!row.candidates.length) return <small className="muted">{row.issue}</small>
  return <details className="sp-evidence"><summary>
    <Image size={15}/>{row.issue ? 'Review evidence' : 'Show evidence'}<ChevronDown size={14}/>
  </summary>
    {row.candidates.map(({region}, i) => {
      const [x,y,w,h] = region.box
      return <figure key={region.id + i}>
        <a className="sp-photo" href={apiUrl('/images/' + region.image_id)} target="_blank" rel="noreferrer">
          <img loading="lazy" alt={'Open full panel for ' + region.text} src={apiUrl('/images/' + region.image_id)}/>
          <span style={{left:x*100+'%',top:y*100+'%',width:w*100+'%',height:h*100+'%'}}/>
        </a>
        <figcaption>“{region.text}” · OCR confidence {region.confidence ?? 'unavailable'}</figcaption>
      </figure>
    })}
  </details>
}

function InfoHeader({data}: {data: Header}) {
  return <div className="spread">
    <div><h2>{data.name}</h2><small className="muted">Analysis {data.analysis_id} · {stamp(data.completed_at)}</small></div>
    {data.mode === 'demo' && <span className="badge"><Info size={15}/>{DEMO} · v{data.version}</span>}
  </div>
}

function Nutrition({id}: {id: string}) {
  const path = resultLink('nutrition', id)
  const {data, notice} = useData<NutritionReport>(path)
  return <>
    <div className="spread"><h1>Nutrition report</h1>
      {data && <a className="btn" href={apiUrl('/' + path)} download={'nutrition-' + id + '.json'}>
        <FileJson size={17}/>Download JSON</a>}</div>
    {notice}
    {data && <>
      <section className="card stack">
        <InfoHeader data={data}/>
        <p className="muted">Values come from the printed panel. They do not affect the screening result. Scoring and dietary advice are unavailable without a reviewed rubric.</p>
        <div className="sp-portions">{[data.serving, data.basis].map(row => <div className="sp-inset" key={row.label}>
          <span className="muted">{row.label}</span>
          <h2>{row.value ? (row === data.basis ? 'Per ' : '') + row.value + ' ' + (row.unit || '') : 'Unknown'}</h2>
          {row.issue && row.candidates.length > 0 && <small>{row.issue}</small>}
          <Evidence row={row}/>
        </div>)}</div>
        {data.issue && <div className="notice row"><AlertCircle size={17}/>{data.issue} No conversion was made.</div>}
      </section>
      <section className="card stack">
        <h2 className="row"><Utensils size={18}/>Nutrient values</h2>
        <small className="muted">Single-column panels only. Values below the {data.threshold} confidence threshold require review. Calculations round half up to two decimal places.</small>
        <div className="sp-nutrients">
          <div className="sp-values"><span>Nutrient</span><span>Printed</span><span>{data.per ? 'Per ' + data.per : 'Converted'}</span></div>
          {data.nutrients.map(row => <div key={row.label} className="sp-nutrient">
            <div className="sp-values"><strong>{row.label}</strong>
              <span>{row.value ? row.value + ' ' + row.unit : 'Unknown'}</span>
              <strong>{row.normalized ? row.normalized + ' ' + row.unit : '—'}</strong>
            </div>
            {row.calculation && <small className="muted">{row.calculation}</small>}
            {row.issue && row.candidates.length > 0 && <small className="row"><AlertCircle size={14}/>{row.issue}</small>}
            <Evidence row={row}/>
          </div>)}
        </div>
      </section>
    </>}
  </>
}

function Weigh({id}: {id: string}) {
  const path = resultLink('scale', id)
  const {data, setData, notice} = useData<History>(path)
  const [unit, setUnit] = useState('g')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [success, setSuccess] = useState('')
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setSuccess('')
    const values = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    try {
      const result = await post<Reading>(path, {
        ...values, connected: values.connected === 'on', calibrated_until: values.calibrated_until || null,
        declared: values.declared || null,
      })
      setData(prev => prev ? {...prev, readings: [result,...prev.readings]} : prev)
      setSuccess('Saved simulated net mass of ' + result.net + ' ' + result.unit + '.')
    } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  return <>
    <h1>Scale simulator</h1>
    {notice}
    {data && <>
      <InfoHeader data={data}/>
      <div className="notice row"><Scale size={18}/>Simulation only. No hardware is connected. Photos cannot measure actual mass. The screening result stays unchanged.</div>
      <div className="sp-two">
        <form className="card stack" onSubmit={save}>
          <h2>Simulate a reading</h2>
          <div className="sp-portions">
            <label>Instrument ID<input name="instrument" defaultValue="SIM-01" required maxLength={80} /></label>
            <label>Mass unit<select name="unit" value={unit} onChange={e => setUnit(e.target.value)}>
              <option value="g">Grams (g)</option><option value="kg">Kilograms (kg)</option>
            </select></label>
          </div>
          <label>Calibration valid through<input type="date" name="calibrated_until"/></label>
          <small className="muted">Leave blank for unknown calibration. Dates use UTC.</small>
          <label className="sp-check"><input name="connected" type="checkbox" defaultChecked/>Simulator connected</label>
          <div className="sp-portions" key={unit}>
            <label>Gross ({unit})<input name="gross" type="number" min="0.000001" max="1000000" step="0.000001" required /></label>
            <label>Tare ({unit})<input name="tare" type="number" min="0" max="1000000" step="0.000001" required /></label>
          </div>
          <label key={'declared-'+unit}>Declared mass ({unit}), optional<input name="declared" type="number" min="0.000001" max="1000000" step="0.000001"/></label>
          <label>Sampling context<textarea name="sampling" required maxLength={300} rows={2} placeholder="Lot, sample number and conditions" /></label>
          {error && <p role="alert" className="error">{error}</p>}
          {success && <p role="status" className="notice">{success}</p>}
          <button className="btn primary" disabled={busy}><Scale size={17}/>{busy ? 'Saving…' : 'Save simulated reading'}</button>
        </form>
        <section className="card stack">
          <h2>Simulation history</h2>
          <p className="muted">Net mass equals gross minus tare. A comparison requires a current calibration and a reviewed maximum permissible error rule.</p>
          {!data.readings.length && <div className="sp-empty"><CalendarClock/>No readings recorded for this inspection.</div>}
          {data.readings.map(r => <article key={r.id} className="sp-inset stack">
            <div className="spread"><h3>Net {r.net} {r.unit}</h3><span className="badge"><Scale size={14}/>Simulator</span></div>
            <small>{r.instrument} · {stamp(r.recorded_at)}</small>
            <p>Gross {r.gross} − tare {r.tare} = {r.net} {r.unit}</p>
            <p>Declared mass · {r.declared ? r.declared + ' ' + r.unit : 'Unknown'}</p>
            <p>Calibration · {r.calibration}{r.calibrated_until && ' (' + r.calibrated_until + ')'}</p>
            <p>{r.sampling}</p>
            {r.comparison ? <p>{r.comparison}</p> : <small className="muted">No comparison. {r.reason}</small>}
          </article>)}
        </section>
      </div>
    </>}
  </>
}

export default function Special(props: Props) {
  const {page, id, go, user} = props
  const allowed = page === 'complaints' ? ['consumer', 'inspector'] : ['inspector', 'manufacturer']
  if (!allowed.includes(user.role)) return <p role="alert" className="error">This page is unavailable for your account.</p>
  return <div className="stack sp" key={user.id + page + id}>
    {page === 'complaints' ? <Complaints {...props}/> : id ? <>
      <div><button className="btn small" onClick={() => go('analysis', id)}><ArrowLeft size={16}/>Back to screening</button></div>
      {page === 'nutrition' ? <Nutrition id={id}/> : <Weigh id={id}/>}
      <small className="muted">{DISCLAIMER}</small>
    </> : <p>Open a completed screening to select an inspection.</p>}
  </div>
}
