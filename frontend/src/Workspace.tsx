import {lazy,useEffect,useState} from 'react'
import {ArrowLeft,ChevronLeft,ChevronRight,CircleCheck,CircleHelp,CircleX,Clock,FilePenLine,Flag,FlaskConical,FolderOpen,Image,LoaderCircle,Package,Plus,RefreshCw,Search,TriangleAlert} from 'lucide-react'
import {go,post,DEMO,DISCLAIMER,type Analysis,type User} from './api'
import {formatDate,useData} from './data'
import {Pack} from './Login'
import Intake from './Intake'
const Report=lazy(()=>import('./Report'))

const icons={draft:FilePenLine,queued:Clock,processing:LoaderCircle,completed:CircleCheck,failed:TriangleAlert,cancelled:CircleX,Pass:CircleCheck,Fail:CircleX,Warning:TriangleAlert,Unverified:CircleHelp}
function Badge({value}:{value:string}){
  const Icon=icons[value as keyof typeof icons] || CircleHelp
  return <span className={'badge '+value}><Icon className={value==='processing'?'spin':''}/>{value}</span>
}
export default function Workspace({user}:{user:User}){
  const [q,setQ]=useState(''),[term,setTerm]=useState(''),[page,setPage]=useState(1),[filter,setFilter]=useState('')
  const [busy,setBusy]=useState(false),[failure,setFailure]=useState('')
  useEffect(()=>{const t=setTimeout(()=>{setTerm(q);setPage(1)},200);return ()=>clearTimeout(t)},[q])
  const params=new URLSearchParams({q:term,page:String(page),limit:'10'})
  if(filter)params.set(filter==='review'?'review':'status',filter==='review'?'true':filter)
  const {data,error,refresh}=useData<{items:Analysis[],total:number}>('/analyses?'+params,5000)
  async function sample(){
    setBusy(true);setFailure('')
    try{go('analysis',(await post<Analysis>('/sample')).id)}
    catch(e){setFailure((e as Error).message)}
    finally{setBusy(false)}
  }
  return <section className="stack desk">
    <div className="page-head">
      <div><h1>{user.role==='inspector'?'Inspection workspace':'Workspace'}</h1>
      <p className="muted">{user.role==='inspector'?'Capture a package or review your assigned inspections.':'Start a label inspection or pick up a saved analysis.'}</p></div>
      <a className="btn primary" href="#new"><Plus/> New analysis</a>
    </div>
    {user.role==='inspector'&&<a className="notice spread" href="#review">Review assigned cases and unresolved evidence<ChevronRight/></a>}
    <article className="card records">
      <div className="spread record-head">
        <h2>Recent analyses {data&&<small>{data.total}</small>}</h2>
        <div className="row">
          <span className="input-icon"><Search/><input aria-label="Search analyses" type="search" value={q} placeholder="Search product or ID" onChange={e=>setQ(e.target.value)}/></span>
          <select aria-label="Filter by status" value={filter} onChange={e=>{setFilter(e.target.value);setPage(1)}}>
            <option value="">All statuses</option><option value="review">Needs review</option>
            {['draft','queued','processing','completed','failed','cancelled'].map(s=><option value={s} key={s}>{s[0].toUpperCase()+s.slice(1)}</option>)}
          </select>
        </div>
      </div>
      {(error||failure)&&<div role="alert" className="error">{error||failure} {error&&<button className="btn small" onClick={refresh}>Retry</button>}</div>}
      {!data&&!error&&<div role="status" className="loading"><LoaderCircle className="spin"/> Loading analyses…</div>}
      {data&&data.items.length===0&&(!term&&!filter&&page===1?
        <div className="first-run">
          <div className="sample-art"><Pack/></div>
          <div>
            <h2>Try your first inspection</h2>
            <p>Run the sample chips packet through OCR to see how two panels become one evidence-linked report.</p>
            <button className="btn" onClick={sample} disabled={busy}>{busy?<LoaderCircle className="spin"/>:<FlaskConical/>} Run sample analysis</button>
            <small>{DEMO}</small>
          </div>
        </div>:
        <div className="loading"><FolderOpen/> No matching records. <button className="btn small" onClick={()=>{setQ('');setFilter('');setPage(1)}}>Clear filters</button></div>)}
      {data&&data.items.length>0&&<>
        <div className="record-row headers"><span>Product & ID</span><span>Created</span><span>Processing</span><span>Result</span><span>Review</span></div>
        {data.items.map(a=><a key={a.id} className="record-row" href={'#analysis/'+a.id}>
          <div className="record-name"><Package/><div><strong>{a.name||'Untitled product'}</strong><small>{a.id}</small></div></div>
          <span className="muted">{formatDate(a.created_at)}</span>
          <span><Badge value={a.status}/></span>
          <span>{a.outcome?<Badge value={a.outcome}/>:<span className="muted">—</span>}</span>
          <span>{a.needs_review?<span className="badge Warning"><Flag/> Needs review</span>:<span className="muted">—</span>}</span>
          <ChevronRight size={16}/>
        </a>)}
        <div className="spread record-foot">
          <button className="btn small" onClick={sample} disabled={busy}><FlaskConical/> Run sample analysis</button>
          {data.total>10&&<div className="row"><button className="icon-btn" aria-label="Previous" disabled={page<2} onClick={()=>setPage(page-1)}><ChevronLeft/></button>
            {page} / {Math.ceil(data.total/10)}<button className="icon-btn" aria-label="Next" disabled={page*10>=data.total} onClick={()=>setPage(page+1)}><ChevronRight/></button></div>}
        </div>
      </>}
    </article>
    <p className="disclaimer">{DISCLAIMER}</p>
  </section>
}

export function Detail({id,user}:{id:string;user:User}){
  const [poll,setPoll]=useState(1300)
  const {data:a,error,refresh}=useData<Analysis>('/analyses/'+id,poll)
  const [failure,setFailure]=useState(''),[busy,setBusy]=useState(false)
  useEffect(()=>{if(a)setPoll(['processing','queued'].includes(a.status)?1300:0)},[a])
  async function retry(){
    setBusy(true);setFailure('')
    try{await post('/analyses/'+id+'/retry');refresh()}
    catch(e){setFailure((e as Error).message)}
    finally{setBusy(false)}
  }
  const issue=(error||failure)&&<div role="alert" className="error">{error||failure} <button className="btn small" onClick={refresh}>Reconnect</button></div>
  if(!a)return issue||<div className="loading" role="status"><LoaderCircle className="spin"/> Opening inspection…</div>
  if(a.status==='draft')return <Intake initial={a}/>
  if(a.status==='completed'&&a.snapshot)return <>{issue}<Report analysis={a} user={user} go={go} refresh={refresh}/></>
  return <section className="stack narrow">
    <a className="row" href="#home"><ArrowLeft size={17}/> Back</a>
    <article className="card stack">
      <div role="status" className="stack"><div className="spread"><Badge value={a.status}/><small>{DEMO}</small></div>
        <h1>{a.name}</h1><p>{a.stage}</p></div>
      <p className="muted">{a.id} · {formatDate(a.created_at)}</p>
      {a.images.map(img=><div key={img.id} className="spread notice"><span className="row"><Image size={18}/>{img.panel} · {img.filename}</span><Badge value={img.status}/></div>)}
      {issue}
      {a.status==='failed'?<><div className="error" role="alert">{a.error||'Processing interrupted. Please retry.'}</div>
        {a.kind!=='complaint'&&<div className="row"><button disabled={busy} onClick={retry} className="btn primary"><RefreshCw/> Retry processing</button><a href="#new" className="btn">Retake photos</a></div>}</>:
        a.status!=='cancelled'&&<p className="muted">You can leave this page and reopen the inspection from your workspace.</p>}
    </article>
  </section>
}
