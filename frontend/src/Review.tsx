import { useState, type FormEvent } from 'react'
import { ArrowRight, CheckCheck, ChevronLeft, ChevronRight, CircleCheck, CircleX, Clock, Flag, Focus, UserRoundCheck } from 'lucide-react'
import { post, type Analysis, type Region, type User, type go } from './api'
import { formatDate, useData } from './data'
import type { Snapshot } from './Report'
import './review.css'

type Props = { user: User; go: typeof go }
type Item = {
  id: string; actor: string; created_at: string; note: string; field_key: string; value: string
  unit: string; region_ids: string[]; status: 'open' | 'accepted' | 'rejected' | 'resolved' | 'confirmed' | 'dismissed'
  decision: string; revision_id: string | null; reviewer: string; decided_at: string
}
type PanelProps = Props & {
  analysis: Analysis; report: Snapshot; show: (r: Region) => void
  refresh: () => void; selected: Region | null
}
const labels: Record<string,string> = {
  net_quantity: 'Net quantity', mrp: 'MRP', manufacture_date: 'Manufacture date',
  use_by: 'Use by', best_before: 'Best before', packing_date: 'Packing date', import_date: 'Import date',
  product_name: 'Product name', batch: 'Batch or lot'
}
const units = ['g','kg','mg','L','mL','cL','count','cm','m','mm']

function Action({ label, action, disabled = false }: {
  label: string; action: () => Promise<void>; disabled?: boolean
}) {
  const [pending,setPending] = useState(false)
  const [error,setError] = useState('')
  const [success,setSuccess] = useState('')
  async function submit() {
    setPending(true)
    setError('')
    setSuccess('')
    try {
      await action()
      setSuccess('Saved')
    } catch (e) { setError((e as Error).message) }
    finally { setPending(false) }
  }
  return <div className="rv-actions">
    <button type="button" className="btn" disabled={disabled || pending} onClick={submit}>
      <UserRoundCheck size={16}/>{pending ? 'Saving…' : label}
    </button>
    {error && <span role="alert" className="error">{error}</span>}
    {success && <span role="status" className="rv-meta">{success}</span>}
  </div>
}

function Assignment({ analysis, refresh, user, report }: PanelProps) {
  const { data, error, refresh: retry } = useData<{id:string;name:string}[]>('/inspectors')
  const [id, setId] = useState(analysis.assigned_id || '')
  const assigned = data?.find(person => person.id === analysis.assigned_id)
  if (error) return <div className="error" role="alert">{error} <button className="rv-link" onClick={retry}>Retry</button></div>
  if (!data) return <p role="status">Loading assignment…</p>
  if (user.id !== analysis.owner_id || report.revision) return <p className="rv-meta">Assigned inspector · {assigned?.name || 'Unassigned'}</p>
  return <div className="card rv-ladder">
    <h3>Inspector access</h3>
    <label>Assigned inspector
      <select value={id} onChange={e=>setId(e.target.value)}>
        <option value="">Unassigned</option>
        {data.map(person=><option key={person.id} value={person.id}>{person.name}</option>)}
      </select>
    </label>
    <p className="rv-meta">{data.length ? 'Assignment shares the images, report, notes and linked corrections with the selected inspector.' : 'No active inspectors are available.'}</p>
    <Action key={id} label={id ? 'Assign inspector' : 'Remove access'} disabled={id === (analysis.assigned_id || '')}
      action={async () => { await post('/analyses/' + analysis.id + '/assign', { inspector_id:id }); refresh() }}/>
  </div>
}

function Proposal({ report, refresh, selected, show }: PanelProps) {
  const [key, setKey] = useState('')
  const [value, setValue] = useState('')
  const [unit, setUnit] = useState('')
  const [note, setNote] = useState('')
  const [region, setRegion] = useState('')
  const [pending,setPending] = useState(false)
  const [error,setError] = useState('')
  const [success,setSuccess] = useState('')
  const current = report.fields.filter(f=>f.key===key)
  const suggested = selected && report.regions.some(r=>r.id===selected.id) ? selected.id : ''
  const evidenceId = region || current[0]?.region_ids[0] || suggested
  const date = !!key && !['net_quantity','mrp','product_name','batch'].includes(key)
  async function submit(e: FormEvent) {
    e.preventDefault()
    setPending(true)
    setError('')
    setSuccess('')
    try {
      await post('/analyses/'+report.id+'/flags',{
        note, field_key:key, value, unit, region_ids:evidenceId ? [evidenceId] : []
      })
      setSuccess(key ? 'Proposal recorded for inspector review.' : 'Flag added to the review queue.')
      setKey(''); setRegion(''); setUnit(''); setValue(''); setNote('')
      refresh()
    } catch(e) { setError((e as Error).message) }
    finally { setPending(false) }
  }
  return <form className="card rv-ladder" onSubmit={submit}>
    <h3>Flag a reading or propose an override</h3>
    <label>Proposed action
      <select value={key} onChange={e=>{
        const next = e.target.value
        const original = report.fields.find(f=>f.key===next)
        setKey(next); setValue(''); setRegion(''); setSuccess('')
        setUnit(next==='mrp' ? 'INR' : next==='net_quantity' ? original?.unit || '' : '')
      }}>
        <option value="">Flag with a note</option>
        {Object.entries(labels).map(([k,label])=><option value={k} key={k}>Correct · {label}</option>)}
      </select>
    </label>
    {!!key && <>
      <p className="rv-meta">Current reading · {current.map(f=>f.value ? [f.value,f.unit].join(' ') : f.raw).join(' / ') || 'No reading'}</p>
      <label>Corrected value {key === 'mrp' ? '(₹)' : ''}
        <input type={date ? 'date' : 'text'} value={value} required maxLength={200}
          placeholder={['mrp','net_quantity'].includes(key) ? 'Number only' : undefined}
          onChange={e=>setValue(e.target.value)}/>
      </label>
      {key === 'net_quantity' && <label>Printed unit
        <select value={unit} required onChange={e=>setUnit(e.target.value)}>
          <option value="">Select unit</option>
          {units.map(u=><option key={u}>{u}</option>)}
        </select>
      </label>}
    </>}
    <label>Evidence region {key ? '' : '(optional)'}
      <select value={evidenceId} required={!!key} onChange={e=>{
        const r=report.regions.find(r=>r.id===e.target.value)
        setRegion(e.target.value)
        if(r)show(r)
      }}>
        <option value="">Choose a line on the label</option>
        {report.regions.map(r=><option key={r.id} value={r.id}>{report.images.find(i=>i.id===r.image_id)?.panel} · {r.text}</option>)}
      </select>
    </label>
    {key && !report.regions.length && <p className="rv-meta">No linked text is available. Flag a note or start a rescan.</p>}
    <label>{key ? 'Reason for correction' : 'Review note'}
      <textarea required maxLength={1000} value={note} onChange={e=>setNote(e.target.value)}/>
    </label>
    <p className="rv-meta">The original report stays unchanged. An accepted correction creates a linked report under the original rule version.</p>
    <div><button className="btn primary" disabled={pending || !note.trim() || !!key && !evidenceId}>
      <Flag size={16}/>{pending ? 'Saving…' : key ? 'Propose correction' : 'Add flag'}
    </button></div>
    {error && <p role="alert" className="error">{error}</p>}
    {success && <p role="status">{success}</p>}
  </form>
}

function FlagCard({ item, user, report, refresh, go, show }: PanelProps & { item: Item }) {
  const [decision,setDecision] = useState('')
  const [reason,setReason] = useState('')
  const [error,setError] = useState('')
  const [pending,setPending] = useState(false)
  const Status = item.status==='open' ? Clock : ['rejected','dismissed'].includes(item.status) ? CircleX : CircleCheck
  async function decide(e: FormEvent) {
    e.preventDefault()
    setPending(true); setError('')
    try {
      await post('/analyses/'+report.id+'/flags/'+item.id+'/decide', { decision, reason })
      refresh()
    } catch(e) { setError((e as Error).message) }
    finally { setPending(false) }
  }
  return <article className="card rv-ladder">
    <div className="rv-spread">
      <h3>{item.field_key ? labels[item.field_key] + ' correction' : 'Review flag'}</h3>
      <span className="rv-tag"><Status size={14}/>{item.status}</span>
    </div>
    <p className="rv-meta">{item.actor} · {formatDate(item.created_at)}</p>
    {item.field_key && <div className="rv-line">
      <del>{report.fields.filter(f=>f.key===item.field_key).map(f=>[f.value||f.raw,f.unit].join(' ')).join(' / ') || 'No reading'}</del>
      <ArrowRight size={14}/><ins>{item.value} {item.unit}</ins>
    </div>}
    <p>{item.note}</p>
    {report.regions.filter(r=>item.region_ids.includes(r.id)).map(r=>
      <button key={r.id} className="rv-link" onClick={()=>show(r)}><Focus size={15}/>Show evidence · {r.text}</button>)}
    {item.status==='open' && user.role==='inspector' && <form className="rv-ladder rv-separate" onSubmit={decide}>
      <label>Review decision
        <select required value={decision} onChange={e=>setDecision(e.target.value)}>
          <option value="">Choose a decision</option>
          {item.field_key ? <><option value="accept">Accept and create a revision</option>
          <option value="reject">Reject proposal</option></> : <><option value="confirm">Confirm flag</option><option value="dismiss">Dismiss flag</option></>}
        </select>
      </label>
      <label>Decision reason<textarea required maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)}/></label>
      <div><button className="btn" disabled={!decision || !reason.trim() || pending}><CheckCheck size={15}/>
        {pending ? 'Saving…' : decision==='accept' ? 'Accept and re-evaluate' : 'Record decision'}
      </button></div>
      {error && <p role="alert" className="error">{error}</p>}
    </form>}
    {item.decision && <div className="rv-tint">
      <p>{item.decision}</p><small>{item.reviewer} · {formatDate(item.decided_at)}</small>
    </div>}
    {item.revision_id && <button className="rv-link" onClick={()=>go('analysis',item.revision_id!)}>View revised report<ArrowRight size={14}/></button>}
  </article>
}

export function ReviewPanel(props: PanelProps) {
  const flags: Item[] = props.analysis.flags || []
  return <div className="rv-ladder">
    <h2>Review activity</h2>
    <Assignment {...props}/>
    {flags.filter(f=>f.status==='open').map(f=><FlagCard key={f.id} item={f} {...props}/>)}
    <Proposal {...props}/>
    <h3>Decisions</h3>
    {flags.every(f=>f.status==='open') && <p className="rv-meta">No decisions recorded.</p>}
    {flags.filter(f=>f.status!=='open').map(f=><FlagCard key={f.id} item={f} {...props}/>)}
  </div>
}

export default function Review({ user, go }: Props) {
  const [all,setAll]=useState(false)
  const [query,setQuery]=useState('')
  const [page,setPage]=useState(1)
  const limit=15
  const {data,error,refresh}=useData<{items:Analysis[];total:number}>(
    '/analyses?status=completed&limit='+limit+(all?'':'&review=true')+'&page='+page+'&q='+encodeURIComponent(query))
  if (user.role !== 'inspector') return <p role="alert" className="error">Inspector access required.</p>
  return <section className="rv">
    <div className="rv-spread">
      <div>
        <div className="rv-label">Inspector queue</div>
        <h1>Needs review{data && !all ? ` (${data.total})` : ''}</h1>
        <p className="muted">Assigned inspections and unresolved evidence awaiting your decision.</p>
      </div>
      <button type="button" className="btn" onClick={refresh}>Refresh</button>
    </div>
    <div className="card rv-flat">
      <div className="rv-pad rv-spread">
        <input className="rv-grow" value={query} type="search" placeholder="Search product or ID" aria-label="Search review queue"
          onChange={e=>{setQuery(e.target.value); setPage(1)}}/>
        <div className="rv-tabs" role="group" aria-label="Queue filter">
          <button type="button" aria-pressed={!all} onClick={()=>{setAll(false);setPage(1)}}>Needs review</button>
          <button type="button" aria-pressed={all} onClick={()=>{setAll(true);setPage(1)}}>All completed</button>
        </div>
      </div>
      {error && <p role="alert" className="rv-pad error">{error}</p>}
      {!data && !error && <p className="rv-pad muted" role="status">Loading inspections…</p>}
      {data && <>
        <div className="rv-list">
          {!data.items.length && <div className="rv-line rv-pad"><CheckCheck size={18}/>{all ? 'No completed inspections match your search.' : 'Queue is clear — no inspections need review right now.'}</div>}
          {data.items.map(a=>{
            const state = a.outcome === 'Pass' ? 'pass' : a.outcome === 'Fail' ? 'fail' : a.outcome === 'Warning' ? 'warning' : 'unverified'
            const OutcomeIcon = a.outcome === 'Pass' ? CircleCheck : a.outcome === 'Fail' ? CircleX : Flag
            return <div className="rv-queue-item" key={a.id}>
              <div>
                <h3>{a.name || 'Untitled package'}</h3>
                <div className="rv-queue-meta">
                  <span className="rv-meta">{a.id} · {formatDate(a.updated_at)}</span>
                  <span className="rv-meta">{a.owner_id===user.id?'Your inspection':'Assigned to you'}</span>
                  <span className="rv-tag" data-state={state}><OutcomeIcon size={13}/>{a.outcome === 'Pass' ? 'Passed' : a.outcome === 'Fail' ? 'Failed' : a.outcome === 'Warning' ? 'Needs review' : 'Unverified'}</span>
                  {a.needs_review && a.outcome !== 'Warning' && <span className="rv-tag" data-state="warning"><Flag size={13}/>Needs review</span>}
                </div>
              </div>
              <button type="button" className="btn small" onClick={()=>go('analysis',a.id)}>Open report <ArrowRight size={15}/></button>
            </div>
          })}
        </div>
        <div className="rv-pad rv-separate rv-spread">
          <span className="rv-meta" role="status">{data.total} inspections · Page {page}</span>
          <div className="rv-line">
            <button type="button" aria-label="Previous cases" className="icon-btn" disabled={page===1} onClick={()=>setPage(page-1)}><ChevronLeft size={17}/></button>
            <button type="button" aria-label="Next cases" className="icon-btn" disabled={page*limit>=data.total} onClick={()=>setPage(page+1)}><ChevronRight size={17}/></button>
          </div>
        </div>
      </>}
    </div>
  </section>
}
