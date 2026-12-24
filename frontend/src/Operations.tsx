import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertCircle, ArrowLeft, ArrowRight, Ban, CheckCircle2, Clock, Download, FileSpreadsheet, KeyRound, Loader, RefreshCw, ScanLine, ShieldCheck, XCircle } from 'lucide-react'
import { api, apiUrl, post, DISCLAIMER, DEMO } from './api'
import type { User } from './api'
import { formatDate, useData } from './data'
import './operations.css'

type Props = { page:string; id?:string; user:User; go:(page:string,id?:string)=>void }
type Row = { product_key:string; name:string; error:string; files:string[]; indices:number[]; id?:string; status?:string; outcome?:string; needs_review?:boolean }
type Batch = { id:string; created_at:string; rows:Row[]; total:number; done:number; counts:Record<string,number> }
type Volume = { total:number; pending:number; uncertain:number; suspected:number; reviewed:number }
type Tile = { code:string; name:string; x:number; y:number } & Partial<Volume>
type Dashboard = {
  aggregate_only:boolean; minimum:number; suppressed:boolean; volume:Partial<Volume>
  categories:string[]; versions:number[]; map:Tile[]; trend:(Volume & { date:string })[]
  rules:{id:string;title:string;total:number;Fail?:number;Unverified?:number}[]
  items:{id:string;name:string;date:string;outcome:string;pending:boolean;version:number}[]
}
type Token = {id:string;label:string;expires:string;revoked?:string;scopes:string[];used:number;daily_quota:number}
type Order = {id:string;status:string;error:string;comparison?:{field:string;listed:string;printed:string;status:string;action:string}[]}
const template = 'product_key,name,category,origin,images\nS01,Snack packet,Food,domestic,front.png|back.png\nS02,Second product,Food,unknown,zero.png\n'
const requestKey = () => [...crypto.getRandomValues(new Uint32Array(4))].join('-').slice(0,40)
const percent = (n:number, d:number) => d ? (100*n/d).toLocaleString('en-IN',{ maximumFractionDigits:1 })+'%' : '—'
const filePath = (f:File) => f.webkitRelativePath ? f.webkitRelativePath.split('/').slice(1).join('/') : f.name

function Problem({text}:{text?:string}) {
  return text ? <p className="error" role="alert">{text}</p> : null
}
function Pager({page,more,change}:{page:number;more:boolean;change:(n:number)=>void}) {
  if (page===1 && !more) return null
  return <div className="row op-page"><button className="btn small" disabled={page===1} onClick={()=>change(page-1)}><ArrowLeft/> Previous</button> Page {page} <button className="btn small" disabled={!more} onClick={()=>change(page+1)}>Next <ArrowRight/></button></div>
}
function Status({text}:{text:string}) {
  const ok=['Pass','completed','Ready','Match'].includes(text)
  const error=['Fail','failed','rejected','Mismatch'].includes(text)
  const waiting=['processing','queued'].includes(text)
  const Icon=ok ? CheckCircle2 : error ? XCircle : waiting ? Clock : text==='cancelled' ? Ban : AlertCircle
  return <span className={'op-state '+(ok?'ok':error?'bad':'')}><Icon/>{text}</span>
}

function Batches({go}:Props) {
  const [page,setPage]=useState(1)
  const [manifest,setManifest]=useState<File>()
  const [files,setFiles]=useState<File[]>([])
  const [preview,setPreview]=useState<Row[]>()
  const [key,setKey]=useState('')
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const list=useData<{items:Batch[];has_more:boolean}>('/batches?page='+page)
  const selected = new Set(preview?.flatMap(r=>r.indices))
  const ready=preview?.filter(r=>!r.error).length ?? 0
  function reset() { setPreview(undefined); setError('') }
  async function send(e:FormEvent) {
    e.preventDefault()
    if (!manifest || !files.length) return
    setBusy(true); setError('')
    try {
      const form = new FormData()
      form.append('manifest',manifest)
      files.forEach((file,index)=>{
        if (!preview || selected.has(index)) {
          form.append('paths',filePath(file))
          if (preview) form.append('images',file,file.name)
        }
      })
      if (!preview) {
        const mapping=await post<{rows:Row[]}>('/batches/validate',form)
        setKey(requestKey()); setPreview(mapping.rows)
      } else {
        form.append('mode','demo')
        const b=await api<Batch>('/batches',{method:'POST',body:form,headers:{'Idempotency-Key':key}})
        go('batches',b.id)
      }
    } catch(e) { setError((e as Error).message) } finally {setBusy(false)}
  }
  function selectFiles(fileList:FileList|null) {
    reset()
    const pictures=Array.from(fileList||[]).filter(f=>/\.(png|jpe?g)$/i.test(f.name))
    if(!pictures.length||pictures.length>100) setError('Select 1–100 JPEG or PNG files.')
    setFiles(pictures.length<=100 ? pictures : [])
  }
  return <div className="stack">
    <div className="page-head"><div><h1>Batches</h1><p className="muted">Screen several products together. Each gets a separate report.</p></div></div>
    <div className="op-columns">
      <form className="card stack" onSubmit={send}>
        <div className="spread"><h2>New batch</h2><a className="btn small" download="labelsure-manifest.csv" href={'data:text/csv;charset=utf-8,'+encodeURIComponent(template)}><Download/> CSV template</a></div>
        <p className="muted">Use one row per product, up to 50 rows. Separate panels with a vertical bar, for example <code>front.png|back.png</code>.</p>
        <label>1. CSV manifest<input type="file" accept=".csv,text/csv" required disabled={busy} onChange={e=>{reset();setManifest(e.target.files?.[0])}}/></label>
        <div className="stack op-tight">
          <label>2. Package photos<input type="file" accept="image/png,image/jpeg" multiple disabled={busy} onChange={e=>selectFiles(e.target.files)}/></label>
          <details>
            <summary>Choose a folder for repeated filenames</summary>
            <p className="muted">Use paths inside the folder, such as <code>tea/front.png</code> and <code>oats/front.png</code>. A new selection replaces the previous one.</p>
            <input aria-label="Package folder" type="file" multiple {...{webkitdirectory:''}} disabled={busy} onChange={e=>selectFiles(e.target.files)}/>
          </details>
          <small className="muted">{files.length} images selected · 1–6 per product · 10 MiB each · 250 MiB total</small>
        </div>
        {preview && <div className="stack op-tight">
          <h3 role="status">{ready} of {preview.length} products mapped</h3>
          <p>Only {selected.size} mapped photos will upload. Rejected rows stay in the summary. The server checks image content after upload.</p>
          <div className="op-preview">{preview.map((r,i)=><div className="op-line" key={i}>
            <div><strong>{r.product_key||'Row '+(i+2)}</strong><small>{r.error || r.files.join(' · ')}</small></div>
            <Status text={r.error?'rejected':'Ready'}/>
          </div>)}</div>
        </div>}
        <Problem text={error}/>
        <div><button className="btn primary" disabled={busy||!manifest||!files.length||!!preview&&!ready}>
          {busy?<Loader className="spin"/>:preview?<ScanLine/>:<FileSpreadsheet/>}
          {busy?'Working…':preview?'Run demo batch':'Check mappings'}</button></div>
        <small className="muted">{DEMO}<br/>{DISCLAIMER}</small>
      </form>
      <section className="card stack">
        <h2>Batch history</h2><Problem text={list.error}/>
        {!list.data && !list.error && <p role="status">Loading batches…</p>}
        {list.data?.items.length===0 && <p className="muted">Your submitted batches will appear here.</p>}
        <div>{list.data?.items.map(b=><a className="op-line" key={b.id} href={'#batches/'+b.id}><div><strong>{b.id.slice(0,8)} · {b.total} products</strong><small>{formatDate(b.created_at)}</small></div><ArrowRight size={17}/></a>)}</div>
        <Pager page={page} more={!!list.data?.has_more} change={setPage}/>
      </section>
    </div>
  </div>
}

function BatchDetail({id}:Props) {
  const [page,setPage]=useState(1)
  const [busy,setBusy]=useState('')
  const [error,setError]=useState('')
  const [done,setDone]=useState(false)
  const {data,error:loadError,refresh}=useData<Batch>('/batches/'+id+'?page='+page,done?0:2500)
  useEffect(()=>{if(data)setDone(data.total===data.done)},[data])
  async function change(r:Row) {
    setBusy(r.id!); setError('')
    try {
      await post('/batches/'+id+'/rows/'+r.id+'/'+(r.status==='failed'?'retry':'cancel'))
      setDone(false)
    } catch(e) {setError((e as Error).message)} finally {refresh();setBusy('')}
  }
  return <div className="stack">
    <div><a href="#batches" className="btn small"><ArrowLeft/> All batches</a></div>
    <div className="spread"><h1>Batch {id?.slice(0,8)}</h1>{data&&<a className="btn" download href={apiUrl('/batches/'+id+'/summary.csv')}><Download/> Export CSV</a>}</div>
    <Problem text={loadError || error}/>
    {!data&&!loadError&&<p role="status">Loading batch…</p>}
    {data&&<section className="card stack">
      <div className="spread" role="status"><h2>{data.done} of {data.total} finished</h2><small>{formatDate(data.created_at)}</small></div>
      <progress value={data.done} max={data.total} aria-label="Products finished"/>
      <div className="row">{Object.entries(data.counts).map(([status,n])=><span key={status}><Status text={status}/> {n}</span>)}</div>
      {!!data.counts.rejected && <p className="notice">Correct rejected rows and submit them in a new manifest. Failed processing jobs can be retried here.</p>}
      <div>{data.rows.map((r,i)=><div className="op-line" key={i}>
        <div><strong>{r.name||'Unnamed row'}</strong><small>{r.product_key}</small>{r.error&&<small className="op-issue">{r.error}</small>}</div>
        <div className="row"><Status text={r.outcome||r.status!}/>{r.needs_review&&<Status text="Needs review"/>}
          {['queued','failed'].includes(r.status!)&&<button className="btn small" disabled={!!busy} onClick={()=>change(r)}>{r.status==='failed'?'Retry':'Cancel'}</button>}
          {r.id&&r.status!=='cancelled'&&<a className="btn small" href={'#analysis/'+r.id}>Open <ArrowRight/></a>}
        </div>
      </div>)}</div>
      <Pager page={page} more={data.total>page*10} change={setPage}/>
      <small className="muted">{DEMO}<br/>{DISCLAIMER}</small>
    </section>}
  </div>
}

function Heatmap({dashboard,choose}:{dashboard:Dashboard;choose:(area:string)=>void}) {
  const [metric,setMetric]=useState<'total'|'suspected'|'reviewed'|'pending'>('total')
  const visible=dashboard.map.filter(cell=>cell.total)
  const max=Math.max(1,...visible.map(cell=>cell[metric]||0))
  return <section className="card stack">
    <div className="spread"><h2>Regional activity</h2>
      <select aria-label="Regional measure" className="op-measure" value={metric} onChange={e=>setMetric(e.target.value as typeof metric)}>
        <option value="total">Inspections</option><option value="suspected">Suspected issues</option>
        <option value="reviewed">Revised failures</option><option value="pending">Review backlog</option>
      </select>
    </div>
    <small className="muted">Opt-in state and territory groups only. A dash hides missing or sparse data. Minimum group size is {dashboard.minimum}.</small>
    {visible.length ? <>
      <div className="op-map" aria-label="Schematic tile map, select a region to filter">
        {dashboard.map.map(cell=>{
          const n=cell[metric]
          const label=cell.name+' · '+(n??'Hidden')+' / '+(cell.total??'Hidden')
          return <button type="button" key={cell.code} className={n===undefined?'':n>max/2?'high':'low'} style={{gridColumn:cell.x,gridRow:cell.y}}
            title={label} aria-label={label} disabled={!cell.total} onClick={()=>choose(cell.name)}>{cell.code}<br/>{n??'–'}</button>
        })}
      </div>
      <details><summary>Region counts and sample sizes</summary>
      {visible.map(cell=><div className="op-line" key={cell.code}><span>{cell.name}</span><b>{cell[metric]??'–'} / {cell.total}</b></div>)}</details>
    </> : <p className="muted">No region has enough shared analyses to display.</p>}
    <small className="muted">The grid is schematic. Revised failures count failed analyses after an accepted correction with no unresolved checks. Other failures are suspected issues.</small>
  </section>
}

const allFilters={start:'',end:'',category:'',region:'',version:'',state:'all',rule:''}
function Analytics({user}:Props) {
  const [selection,setSelection]=useState(allFilters)
  const [page,setPage]=useState(1)
  function update(filters:Partial<typeof allFilters>) {
    setSelection(s=>({...s,...filters}));setPage(1)
  }
  const query=new URLSearchParams({page:String(page)})
  for(const [key,value] of Object.entries(selection)) if(value) query.set(key,value)
  const {data:d,error,refresh}=useData<Dashboard>('/analytics?'+query,30000)
  const regions=useData<string[]>('/regions')
  const n=d?.volume.total||0
  const peak=Math.max(1,...(d?.trend.map(x=>x.total)||[]))
  return <div className="stack">
    <div className="spread">
      <div><h1>Analytics</h1><p className="muted">{user.role==='maintainer'?'Restricted aggregates':user.role==='inspector'?'Your own and assigned analyses':'Your own analyses'} · Demo rules only</p></div>
      <button className="btn" onClick={refresh}><RefreshCw/> Refresh</button>
    </div>
    <section className="card stack">
      <div className="op-filters">
        <label>From<input type="date" value={selection.start} onChange={e=>update({start:e.target.value})}/></label>
        <label>Through<input type="date" value={selection.end} onChange={e=>update({end:e.target.value})}/></label>
        <label>Category<select value={selection.category} onChange={e=>update({category:e.target.value})}>
          <option value="">All categories</option>{[...new Set([...(d?.categories||[]),selection.category])].filter(Boolean).map(x=><option key={x}>{x}</option>)}</select></label>
        <label>Region<select value={selection.region} onChange={e=>update({region:e.target.value})}>
          <option value="">All regions</option>{regions.data?.map(x=><option key={x}>{x}</option>)}</select></label>
        <label>Rule version<select value={selection.version} onChange={e=>update({version:e.target.value})}>
          <option value="">All versions</option>{[...new Set([...(d?.versions||[]).map(String),selection.version])].filter(Boolean).map(x=><option key={x} value={x}>Version {x}</option>)}</select></label>
        <label>Review state<select value={selection.state} onChange={e=>update({state:e.target.value})}>
          <option value="all">All states</option><option value="pending">Needs review</option><option value="clear">No open review</option><option value="revised">Revisions</option></select></label>
      </div>
      <div className="spread"><small className="muted">Counts completed analyses by creation date in UTC. Each revision counts separately.</small>
        {selection.rule&&<button className="btn small" onClick={()=>update({rule:''})}>Clear {selection.rule} failures</button>}
        <button className="btn small" onClick={()=>update(allFilters)}>Reset filters</button>
      </div>
    </section>
    <Problem text={error||regions.error}/>
    {!d&&!error&&<p role="status">Loading saved analyses…</p>}
    {d&&(!n?<section className="card"><h2>{d.suppressed?'Results withheld':'No matching analyses'}</h2><p className="muted">{d.suppressed?'At least '+d.minimum+' analyses are needed to show this group. Try a broader period.':'Complete a demo inspection or adjust the filters.'}</p></section>:<>
      <div className="op-metrics">
        <div className="card">Analyses<strong>{n}</strong><small>Completed</small></div>
        <div className="card">Needs review<strong>{d.volume.pending}</strong><small>Outstanding reviews</small></div>
        <div className="card">Uncertainty<strong>{percent(d.volume.uncertain!,n)}</strong><small>{d.volume.uncertain} of {n} with unverified checks</small></div>
        <div className="card">Suspected issues<strong>{d.volume.suspected}</strong><small>{d.volume.reviewed} additional revised failures</small></div>
      </div>
      <div className="op-columns">
        <div className="stack">
          <section className="card stack">
            <h2>Results by check</h2>
            <p className="muted">Failures and unverified readings out of all evaluations, including uncertain ones.</p>
            {d.rules.map(rule=><div key={rule.id} className="op-line">
              <div><strong>{rule.title}</strong><small>{rule.Fail||0} failed · {rule.Unverified||0} unverified · {rule.total} evaluated</small></div>
              <button className="btn small" aria-label={'Filter failures for '+rule.title} disabled={!rule.Fail} onClick={()=>update({rule:rule.id})}>{percent(rule.Fail||0,rule.total)} failed {!!rule.Fail&&<ArrowRight/>}</button>
            </div>)}
            {!d.rules.length&&<p>No reportable checks.</p>}
          </section>
          <section className="card stack">
            <h2>Daily volume</h2>
            <div className="op-preview">
              {[...d.trend].reverse().map(day=><div key={day.date} className="op-line">
                <span>{day.date}</span><progress max={peak} value={day.total} aria-label={day.date+' volume'}/>
                <span>{day.total} · {day.pending} pending</span>
              </div>)}
              {!d.trend.length&&<p>No daily groups meet the privacy threshold.</p>}
            </div>
          </section>
        </div>
        <Heatmap dashboard={d} choose={region=>update({region})}/>
      </div>
      {!d.aggregate_only&&<section className="card stack">
        <h2>Matching analyses</h2>
        <div>{d.items.map(a=><a key={a.id} href={'#analysis/'+a.id} className="op-line"><div><strong>{a.name}</strong><small>{a.date} · Version {a.version} · {a.id.slice(0,8)}</small></div>
          <div className="row"><Status text={a.outcome}/>{a.pending&&<Status text="Needs review"/>}<ArrowRight size={16}/></div></a>)}</div>
        <Pager page={page} more={n>page*10} change={setPage}/>
      </section>}
    </>)}
    <small className="muted">{DISCLAIMER}</small>
  </div>
}

async function partner(path:string,token:string,form?:FormData,key?:string):Promise<Order> {
  const headers=new Headers({Authorization:'Bearer '+token.trim()})
  if(key)headers.set('Idempotency-Key',key)
  const res=await fetch(apiUrl('/v1/'+path),{headers,credentials:'omit',cache:'no-store',method:form?'POST':'GET',body:form})
  const data=await res.json()
  if(!res.ok)throw new Error(typeof data.detail==='string'?data.detail:'Check the listing and the uploaded photos.')
  return data
}

function Partners() {
  const {data,refresh,error}=useData<Token[]>('/partner-keys')
  const [issued,setIssued]=useState('')
  const [token,setToken]=useState('')
  const [key,setKey]=useState(requestKey)
  const [problem,setProblem]=useState('')
  const [order,setOrder]=useState<Order>()
  const [busy,setBusy]=useState(false)
  const [checking,setChecking]=useState(false)
  const [listingError,setListingError]=useState('')
  const [permission,setPermission]=useState(false)
  async function issue(e:FormEvent<HTMLFormElement>) {
    e.preventDefault(); setBusy(true); setProblem('')
    const form=new FormData(e.currentTarget)
    try {
      const created=await post<Token&{token:string}>('/partner-keys',{label:form.get('label'),scopes:form.getAll('scope')})
      setIssued(created.token); setToken(created.token); refresh()
    } catch(e) { setProblem((e as Error).message) } finally {setBusy(false)}
  }
  async function revoke(id:string) {
    if(!window.confirm('Revoke this key? Requests using it will stop working immediately.'))return
    setBusy(true); setProblem('')
    try {
      await api('/partner-keys/'+id,{method:'DELETE'})
      if (issued.startsWith('ls_'+id+'.'))setIssued('')
      if (token.startsWith('ls_'+id+'.'))setToken('')
      refresh()
    } catch(e) { setProblem((e as Error).message) } finally {setBusy(false)}
  }
  async function check(e:FormEvent<HTMLFormElement>){
    e.preventDefault(); setListingError(''); setChecking(true); setOrder(undefined)
    const input = new FormData(e.currentTarget)
    const form=new FormData()
    for(const f of input.getAll('images'))form.append('images',f)
    form.append('listing',JSON.stringify({name:input.get('name'),quantity:input.get('quantity')||null,
      unit:input.get('unit'),mrp:input.get('mrp')||null}))
    form.append('mode','demo');form.append('permitted','yes')
    try {
      setOrder(await partner('prelisting',token,form,key))
      refresh()
    } catch(e) {setListingError((e as Error).message); setChecking(false)}
  }
  useEffect(()=>{
    if(!order||!checking) return
    let alive=true
    const timer=window.setTimeout(async()=>{
      try {
        const path='submissions/'+order.id
        const next=await partner(path,token)
        if(!alive)return
        if(next.status==='completed'){
          const report=await partner(path+'/report',token)
          if(alive){setOrder(report);setChecking(false)}
        } else if(['failed','cancelled'].includes(next.status)){
          setOrder(next);setChecking(false)
        } else setOrder(next)
      } catch(e) { if(alive){setListingError((e as Error).message);setChecking(false)} }
    },1200)
    return ()=>{alive=false;clearTimeout(timer)}
  },[order,token,checking])
  return <div className="stack">
    <div className="page-head"><div><h1>Partner sandbox</h1>
      <p className="muted">Test the local v1 API with permitted photos. Live marketplace access is disconnected.</p></div></div>
    <div className="op-columns">
      <div className="stack">
        <form className="card stack" onSubmit={issue}>
          <h2>Issue a sandbox key</h2>
          <p className="muted">Each key can access only its own submissions. Keys expire after 30 days and allow 20 new submissions per UTC day.</p>
          <label>Integration name<input name="label" required maxLength={64} placeholder="e.g. Seller preview"/></label>
          <fieldset><legend>Allowed operations</legend>
            <div className="op-scopes">{['submit','status','report','prelisting'].map(scope=><label className="op-check" key={scope}>
              <input type="checkbox" name="scope" defaultChecked={scope!=='submit'} value={scope}/>{scope}</label>)}</div>
          </fieldset>
          <div><button className="btn" disabled={busy||checking}><KeyRound/> Issue key</button></div>
          {issued&&<div className="notice stack"><strong>Save this secret securely. It is shown only now.</strong>
            <input aria-label="New secret key" value={issued} readOnly onFocus={e=>e.target.select()}/>
            <button type="button" className="btn small" onClick={()=>setIssued('')}>Hide secret</button></div>}
          <Problem text={problem||error}/>
        </form>
        <section className="card stack">
          <h2>Key history</h2>
          {data?.length===0&&<p className="muted">No sandbox keys issued yet.</p>}
          {data?.map(k=><div key={k.id} className="op-line">
            <div><strong>{k.label}</strong><small>{k.scopes.join(' · ')}</small><small>{k.used}/{k.daily_quota} today · Expires {k.expires}</small></div>
            {k.revoked?<span className="op-state"><Ban/> Revoked</span>:k.expires<=new Date().toISOString().slice(0,10)?<span className="op-state"><Clock/> Expired</span>:<button onClick={()=>revoke(k.id)} className="btn small" disabled={busy||checking}>Revoke</button>}
          </div>)}
        </section>
      </div>
      <form className="card stack" onSubmit={check} onChange={()=>{setKey(requestKey());setOrder(undefined);setListingError('')}}>
        <h2>Seller pre-listing check</h2>
        <p className="muted">Compare product details with printed declarations. This sandbox never changes a live listing.</p>
        <fieldset disabled={checking} className="stack">
          <label>Sandbox key<input type="password" autoComplete="off" value={token} onChange={e=>setToken(e.target.value)} required placeholder="Issue a key or paste one here"/></label>
          <small className="muted">Requires prelisting, status and report scopes.</small>
          <label>Listed product name<input name="name" required maxLength={120}/></label>
          <div className="op-fields">
            <label>Quantity<input name="quantity" inputMode="decimal" placeholder="120"/></label>
            <label>Unit<select name="unit">{['g','kg','mL','L'].map(u=><option key={u}>{u}</option>)}</select></label>
            <label>MRP (₹)<input name="mrp" inputMode="decimal" placeholder="40.00"/></label>
          </div>
          <label>Package photos<input type="file" name="images" required multiple accept="image/jpeg,image/png"/></label>
          <label className="op-check"><input type="checkbox" required checked={permission} onChange={e=>setPermission(e.target.checked)}/>I have permission to process these photos.</label>
        </fieldset>
        <div><button className="btn primary" disabled={!permission||checking||!token}><ShieldCheck/>{checking?'Comparing…':'Run demo comparison'}</button></div>
        <Problem text={listingError}/>
        {order&&<div className="stack" aria-live="polite">
          <div className="spread"><Status text={order.status}/><a href={'#analysis/'+order.id}>Open analysis</a></div>
          <Problem text={order.error}/>
          {order.comparison?.map(c=><div key={c.field} className="op-line">
            <div><strong>{c.field.replace('_',' ')} · {c.listed}</strong><small>Printed {c.printed||'—'}</small><small>{c.action}</small></div>
            <Status text={c.status}/>
          </div>)}
        </div>}
        <small className="muted">{DEMO}<br/>{DISCLAIMER}</small>
      </form>
    </div>
  </div>
}

export default function Operations(props:Props) {
  return <div className="operations">{props.page==='analytics'?<Analytics {...props}/>:props.page==='partners'?<Partners/>:props.id?<BatchDetail {...props}/>:<Batches {...props}/>}</div>
}
