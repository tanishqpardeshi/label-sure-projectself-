import {useState} from 'react'
import {BookOpen,ExternalLink,Save,ShieldCheck,Search} from 'lucide-react'
import {api,post,CATEGORIES,ORIGINS,roleNames,type User,type go} from './api'
import {useData} from './data'
import './india.css'

type Rule={focus:boolean;id:string;title:string;framework:string;clause:string;description:string;url:string;status:string;action:string;reason:string;region_ids:string[]}
type Note={action?:string;target_version?:number;retired_from?:string;retired_by?:number;retirement?:string;version?:number;state?:string;can_review?:boolean;reviewer?:string;reviewed_at?:string;reason?:string;id:string;rule:string;administrator:string;citation:string;text:string;region:string;start:string;end:string}
type Data={review_enabled?:boolean;preferences:Record<string,string|boolean>;views:string[];packages:string[];rules:Rule[];history:Note[]}

function Definitions({rules,notes,show}:{rules:Rule[];notes:Note[];show?:(id:string)=>void}){
 const [filter,setFilter]=useState(''),[group,setGroup]=useState(''),[excluded,setExcluded]=useState(false)
 const list=rules.filter(r=>(excluded||r.status!=='Excluded')&&(!group||group===r.framework)&&[r.title,r.framework,r.clause,r.description,r.id].join(' ').toLowerCase().includes(filter.toLowerCase()))
 return <div className="stack india">
 <div className="inline-fields"><label><span><Search size={14}/> Search rules</span><input placeholder="Try MRP or Rule 6" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
 <label>Framework<select value={group} onChange={e=>setGroup(e.target.value)}><option value="">All frameworks</option>{[...new Set(rules.map(r=>r.framework))].map(f=><option key={f}>{f}</option>)}</select></label></div>
 <div className="spread"><b>{list.length} of {rules.length} references</b><label className="choice"><input type="checkbox" checked={excluded} onChange={e=>setExcluded(e.target.checked)}/> Include excluded rules</label></div>
 {!list.length&&<p>No matches. Change your filters or include excluded rules.</p>}
 <div>{list.map(r=><details key={r.id} className="definition">
 <summary><span><small>{r.focus?'★ Suggested · ':''}{r.framework} · {r.clause}</small><strong>{r.title}</strong></span><span className="badge"><BookOpen size={14}/>{r.status}</span></summary>
 <div className="stack"><p>{r.id} · {r.description}</p><p><b>Applicability</b> · {r.reason}</p><p><b>Next step</b> · {r.action}</p>
 {show&&r.region_ids.map((id,i)=><button key={id} className="btn small" onClick={()=>show(id)}>Show evidence {i+1}</button>)}
 {notes.filter(n=>n.rule===r.id).map(n=><aside className="notice" key={n.id}><b>{n.citation}</b> {n.version && <small>v{n.version} · Guidance only</small>}<p>{n.text}</p><small>{n.administrator} · {n.region||'India'} · {n.start} – {n.end||'open'}</small></aside>)}
 {r.url&&<a className="row" href={r.url} target="_blank" rel="noopener noreferrer">Official reference <ExternalLink size={15}/></a>}
 </div></details>)}</div></div>
}

export function IndiaReport({report,show}:{report:any;show:(id:string)=>void}){
 if(!report.india)return null
 const c=report.context
 return <details className="card india"><summary>India reference checklist · {c.perspective} · {c.package}</summary>
 <div className="stack"><p>{c.guidance_version} · {c.date} · {c.region||'India'} · {c.online?'Online sales':'Package review'}</p><p>Draft guidance only. Printed evidence does not establish legal compliance. These references do not affect the demo result.</p>
 <Definitions rules={report.india} notes={c.reference_notes} show={show}/></div></details>
}

export default function India({user}:{user:User;go:typeof go}){
 const {data,error,refresh}=useData<Data>('/india')
 const {data:regions}=useData<string[]>('/regions')
 const [saved,setSaved]=useState<Data>(),[message,setMessage]=useState(''),[busy,setBusy]=useState(false)
 const [action,setAction]=useState('add')
 const d=saved||data
 if(!d)return <div role="status">{error||'Loading guidance…'} {error&&<button className="btn" onClick={refresh}>Retry</button>}</div>
 const p=d.preferences
 const choices=(name:string,title:string,values:string[])=><label>{title}<select name={name} defaultValue={String(p[name])}>{values.map(v=><option key={v} value={v}>{v||'India · no state selected'}</option>)}</select></label>
 async function save(form:HTMLFormElement,note=false){
 const body=Object.fromEntries(new FormData(form))
 setBusy(true);setMessage('')
 try{
 const changed=note?await post<Data>('/india/notes',{...body,end:body.end||null}):await api<Data>('/india',{method:'PUT',body:JSON.stringify({...body,online:body.online==='on'})})
 setSaved(changed);setMessage(note?'Reference note recorded. Historical reports are unchanged.':'Preferences saved. The checklist below has been updated.')
 if(note){form.reset();setAction('add')}
 }catch(e){setMessage((e as Error).message)}finally{setBusy(false)}
 }
 return <div className="stack india">
 <div className="spread"><h1>India rules</h1><span className="badge"><ShieldCheck size={16}/>Account · {roleNames[user.role]}</span></div>
 <p>Explore Indian packaging and consumer protection requirements. These draft references need legal review. Selecting a perspective changes guidance only.</p>
 <form className="card stack" onSubmit={e=>{e.preventDefault();save(e.currentTarget)}}>
 <h2>Rule preferences</h2>
 <div className="inGrid">{choices('perspective','Guidance for',d.views)}{choices('package','Package type',d.packages)}{choices('category','Product category',CATEGORIES)}{choices('origin','Origin',ORIGINS)}{choices('region','State or territory',['',...(regions||[])])}<label>Reference date<input required name="date" type="date" defaultValue={String(p.date)}/></label></div>
 <label>Claimed exception <input name="exception" placeholder="Record the provision for review" maxLength={300} defaultValue={String(p.exception)}/></label>
 <label className="choice"><input name="online" type="checkbox" defaultChecked={!!p.online}/> Sold online</label>
 <p className="muted">MSME status alone grants no exemption. New inspections use your perspective and package defaults. Confirm product details and location separately for each inspection.</p>
 <div className="spread"><button className="btn primary" disabled={busy}><Save size={16}/>Save preferences</button><a href={user.role==='consumer'?'#complaints':user.role==='maintainer'?'#rules':'#new'}>{user.role==='consumer'?'File a complaint':user.role==='maintainer'?'Manage demo rules':'New analysis'} →</a></div>
 </form>
 {user.role==='maintainer'&&<details className="card"><summary>Administrator · add a reference note</summary><form className="stack" onSubmit={e=>{e.preventDefault();save(e.currentTarget,true)}}>
 <p>Signed as {user.name}. {d.review_enabled?'A second administrator must accept each draft for guidance only.':'Notes are visible to all users.'} They cannot publish legal checks or change prior reports.</p>
 {d.review_enabled&&<label>Action<select name="action" value={action} onChange={e=>setAction(e.target.value)}>
 <option value="add">Add guidance</option><option value="replace">Replace guidance</option><option value="withdraw">Withdraw guidance</option></select></label>}
 {action!=='add'?<label>Accepted note (rule and territory retained)<select required name="target" defaultValue="">
 <option disabled value="">Select version</option>
 {d.history.filter(n=>n.state==='accepted'&&!n.retired_from&&n.action!=='withdraw').map(n=><option key={n.id} value={n.id}>{n.rule} v{n.version} · {n.region||'India'} · {n.start} · {n.citation}</option>)}
 </select></label>:<label>Rule definition<select name="rule">{d.rules.map(r=><option key={r.id} value={r.id}>{r.title}</option>)}</select></label>}
 <label>Official citation<input name="citation" required minLength={5} maxLength={260}/></label><label>Amendment or review note<textarea name="text" required minLength={12} maxLength={600}/></label>
 <div className="inGrid">{action==='add'&&choices('region','Territory',['',...(regions||[])])}<label>Effective from<input type="date" name="start" required/></label> {action!=='withdraw'&&<label>Until<input type="date" name="end"/></label>}</div>
 <button className="btn" disabled={busy}>Record signed note</button></form></details>}
 <div role="status">{message}</div>
 <section className="stack card"><h2>Rule definitions · {String(p.perspective)}</h2>
 <Definitions rules={d.rules} notes={d.history.filter(n=>(!d.review_enabled||(n.state==='accepted'&&n.action!=='withdraw'&&(!n.retired_from||String(p.date)<n.retired_from)))&&d.rules.some(r=>r.id===n.rule&&r.status!=='Excluded')&&(!n.region||n.region===p.region)&&n.start<=String(p.date)&&(!n.end||n.end>=String(p.date)))}/></section>
 {d.history.length>0&&<details className="card"><summary>Reference history · {d.history.length}</summary>{d.history.map(n=><article className="stack" key={n.id}><p>{n.rule} {n.version && 'v'+n.version} · {n.state} {n.target_version&&(' · '+n.action+' v'+n.target_version)} {n.retired_from&&(' · '+n.retirement+' by v'+n.retired_by+' from '+n.retired_from)} · {n.administrator} · {n.start} – {n.end||'open'} · {n.region||'India'} · {n.citation} · {n.text}</p>
 {n.reviewer&&<small>{n.reviewer} · {n.reviewed_at} · {n.reason}</small>}
 {n.can_review&&<form className="stack" onSubmit={async e=>{
   e.preventDefault()
   const body=Object.fromEntries(new FormData(e.currentTarget))
   setBusy(true)
   try{setSaved(await post<Data>('/india/notes/'+n.id+'/review',body));setMessage('Decision recorded for guidance only.')}
   catch(error){setMessage((error as Error).message)}finally{setBusy(false)}
 }}>
 <label>Reference decision<select name="state" required defaultValue=""><option value="" disabled>Choose decision</option><option value="accepted">Accept for draft guidance only</option><option value="rejected">Reject</option></select></label>
 <label>Review reason<textarea name="reason" required maxLength={600}/></label>
 <button className="btn" disabled={busy}>Record decision</button></form>}
 </article>)}</details>}
 </div>
}
