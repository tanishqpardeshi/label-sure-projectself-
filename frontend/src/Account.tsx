import {useState} from 'react'
import type {FormEvent} from 'react'
import {BookOpen, ArrowUpRight, Bell, BellRing, Check, CircleCheck, Save, Send, TriangleAlert} from 'lucide-react'
import {api,go,post,roleNames,PERSPECTIVES,type User} from './api'
import {formatDate,useData} from './data'

export type Alert={id:string;message:string;created_at:string;read:boolean;analysis_id:string|null}

export function Notifications({alerts,error,refresh}:{alerts?:Alert[];error?:string;refresh:()=>void}){
  const [failure,setFailure]=useState('')
  async function read(item:Alert){
    try{await post('/notifications/'+item.id+'/read');setFailure('');refresh()}
    catch(e){setFailure((e as Error).message)}
  }
  return <section className="stack">
    <div className="page-head"><h1>Notifications</h1><a href="#profile">Manage preferences</a></div>
    {(error||failure)&&<div className="error" role="alert">{error||failure}</div>}
    {!error&&!alerts&&<p role="status">Loading notices…</p>}
    {alerts?.length===0&&<div className="card row"><Bell/> No notifications yet.</div>}
    {alerts?.map(item=><article key={item.id} className="card spread">
      <div><h3 className="row">{item.read?<Check size={18}/>:<BellRing size={18} color="var(--teal)"/>}{item.message}</h3><small className="muted">{formatDate(item.created_at)} · {item.read?'Read':'Unread'}</small></div>
      <div className="row">{!item.read&&<button className="btn small" onClick={()=>read(item)}>Mark as read</button>}
        {item.analysis_id&&<button className="btn small" onClick={()=>go('analysis',item.analysis_id!)}>Open record</button>}</div>
    </article>)}
  </section>
}
function IndiaPreferences({user}:{user:User}){
  const {data,error,refresh,loading}=useData<{preferences:{perspective:string}}>('/india',0,10000)
  const [choice,setChoice]=useState('')
  const [state,setState]=useState<'idle'|'pending'|'saved'>('idle')
  const [failure,setFailure]=useState('')
  const perspective=choice||data?.preferences?.perspective||roleNames[user.role]
  async function save(event:FormEvent<HTMLFormElement>){
    event.preventDefault()
    setState('pending');setFailure('')
    try{
      await api('/india',{method:'PUT',body:JSON.stringify({perspective})})
      setState('saved');refresh()
    }catch(e){setFailure((e as Error).message);setState('idle')}
  }
  return <form className="stack card" onSubmit={save}>
    <h2 className="row"><BookOpen size={20}/>India rules</h2>
    <p className="muted">Choose which guidance you see. Your account permissions stay the same.</p>
    {error&&<div className="error" role="alert">{error} <button type="button" className="btn small" onClick={refresh}>Retry</button></div>}
    {!loading&&!error&&<>
      {!data?.preferences?.perspective&&<p role="status">No preference saved. Choose a perspective below.</p>}
      <label>Guidance perspective
        <select value={perspective} disabled={state==='pending'} onChange={e=>{setChoice(e.target.value);setState('idle');setFailure('')}}>
          {PERSPECTIVES.map(p=><option key={p}>{p}</option>)}
        </select>
      </label>
      <div className="spread">
        <button className="btn" disabled={state==='pending'}><Save/>Save perspective</button>
        <a className="row" href="#india">India rules & preferences <ArrowUpRight size={16}/></a>
      </div>
    </>}
    {loading&&<p role="status">Loading preferences…</p>}
    {failure&&<p role="alert" className="error">{failure}</p>}
    {state==='saved'&&<p role="status" className="notice">Guidance preference saved.</p>}
  </form>
}
export function Profile({user,save}:{user:User;save:(u:User)=>void}){
  const [prefs,setPrefs]=useState(user.prefs),[name,setName]=useState(user.name)
  const [notice,setNotice]=useState(''),[thanks,setThanks]=useState('')
  const [pending,setPending]=useState(false)
  async function submit(event:FormEvent<HTMLFormElement>,isFeedback=false){
    event.preventDefault()
    setPending(true)
    const form=event.currentTarget
    const response=isFeedback?setThanks:setNotice
    try{
      if(isFeedback){
        const data=new FormData(form)
        await post('/feedback',{rating:Number(data.get('rating')),comment:data.get('comment')})
        form.reset()
        response('Thanks for sharing your feedback.')
      }else{
        const account=await api<User>('/me',{method:'PATCH',body:JSON.stringify({name,prefs})})
        save(account);response('Settings saved.')
      }
    }catch(e){response((e as Error).message)}
    finally{setPending(false)}
  }
  return <section className="stack">
    <h1>Profile & preferences</h1>
    <div className="split">
      <form onSubmit={submit} className="stack card">
        <h2>Your account</h2><p className="muted">{user.email} · {roleNames[user.role]}</p>
        <label>Display name<input required maxLength={70} value={name} onChange={e=>setName(e.target.value)}/></label>
        <h3>In-app notifications</h3>
        {(['assignment','review','batch','rules'] as const).map((key,i)=><label key={key} className="choice"><input type="checkbox" checked={prefs[key]??true} onChange={e=>setPrefs({...prefs,[key]:e.target.checked})}/>{['New assignments','Review decisions','Batch completion','Rule updates'][i]}</label>)}
        <button className="btn primary" disabled={pending}><Save/> Save preferences</button>
        {notice&&<p role="status">{notice}</p>}
      </form>
      <div className="stack">
      <IndiaPreferences user={user}/>
      <form onSubmit={e=>submit(e,true)} className="stack card">
        <h2>Give feedback</h2>
        <label>How easy was your inspection?<select name="rating" required defaultValue=""><option disabled value="">Rate your experience</option>{['Very difficult','Difficult','Neutral','Easy','Very easy'].map((r,i)=><option value={i+1} key={r}>{i+1} · {r}</option>)}</select></label>
        <label>Comment (optional)<textarea rows={4} maxLength={500} name="comment" placeholder="Please leave out private details."/></label>
        <button className="btn" disabled={pending}><Send/> Send feedback</button>
        {thanks&&<p role="status">{thanks}</p>}
      </form>
      </div>
    </div>
  </section>
}
export function Readiness(){
  const {data,error,refresh}=useData<{items:{name:string;status:string;details:string}[]}>('/readiness',20000)
  return <section className="stack">
    <div className="page-head"><h1>System readiness</h1><button className="btn" onClick={refresh}>Refresh</button></div>
    {error&&<p className="error" role="alert">{error}</p>}
    {!data&&!error&&<p role="status">Checking services…</p>}
    {data?.items.map(item=><article key={item.name} className="card stack">
      <div className="spread"><h2>{item.name}</h2><span className="badge">{/^(ready|active|online|healthy|ok|postgresql|minio|s3|reportlab|tesseract \(available\)|paddle \(available\)|python \((tesseract|paddle)\))$/i.test(item.status)?<CircleCheck/>:<TriangleAlert/>}{item.status}</span></div>
      <p className="muted">{item.details}</p>
    </article>)}
  </section>
}
