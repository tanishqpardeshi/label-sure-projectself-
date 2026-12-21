import {useState} from 'react'
import {api,roleNames,type User} from './api'
import {formatDate,useData} from './data'
import {CircleCheck, CirclePause} from 'lucide-react'

type Account = Pick<User,'email'|'role'|'id'|'name'> & {active:boolean}
type Event = {id:string;actor_id:string|null;action:string;target_id:string;created_at:string}
type Privacy = {pending:number;days:number|null;records:{id:string;kind:string;count:number;created_at:string;status:string;expired:boolean}[]}
const roles=Object.entries(roleNames).map(([key,label])=><option key={key} value={key}>{label}</option>)

function Audit(){
  const [filter,setFilter]=useState('')
  const {data,error,refresh}=useData<Event[]>('/audit?q='+encodeURIComponent(filter),0,15000)
  return <section className="stack">
    <h1>Audit log</h1>
    <label>Filter by action, actor ID, target or date
      <input type="search" value={filter} onChange={e=>setFilter(e.target.value)} placeholder="review.override"/>
    </label>
    <div><button className="btn" onClick={refresh}>Refresh</button></div>
    {error?<p className="error" role="alert">{error}</p>:!data?<p>Loading events…</p>:!data.length?<p>No matching events.</p>:
      <ol className="card stack">{data.map(e=><li className="spread" key={e.id}>
        <div><strong>{e.action}</strong><p>{formatDate(e.created_at)}</p></div>
        <div>Actor · {e.actor_id||'Unauthenticated'}<p>Target · {e.target_id}</p></div>
      </li>)}</ol>}
  </section>
}

export default function Admin({page,user}:{page:'users'|'privacy';user:User}){
  const {data,error,refresh}=useData<Account[]|Privacy>('/'+page,0,15000)
  const [busy,setBusy]=useState(false)
  const [issue,setIssue]=useState('')
  const [notice,setNotice]=useState('')
  async function change(path:string,method:string,body:unknown,success:string,form?:HTMLFormElement){
    setBusy(true);setIssue('');setNotice('')
    try{
      const response=await api(path,{method,body:JSON.stringify(body)})
      if(method==='DELETE' && response.cleanup!=='confirmed')throw Error('Cleanup could not be confirmed.')
      setNotice(success);form?.reset();refresh()
    }catch(e){setIssue((e as Error).message)}
    finally{setBusy(false)}
  }
  return <section className="stack">
    <h1>{page==='users'?'User access':'Retention & privacy'}</h1>
    {notice&&<p role="status" className="notice">{notice}</p>}
    {(error||issue)&&<div role="alert" className="error">{error||issue} <button className="btn" onClick={refresh}>Reload</button></div>}
    {!data&&!error&&<p>Loading…</p>}
    {Array.isArray(data)&&<>
      <form className="card stack" onSubmit={e=>{
        e.preventDefault()
        void change('/users','POST',Object.fromEntries(new FormData(e.currentTarget)),'Account provisioned.',e.currentTarget)
      }}>
        <h2>Provision account</h2>
        <div className="row">
          <label>Name<input required name="name" maxLength={100}/></label>
          <label>Email<input required type="email" name="email"/></label>
          <label>Role<select name="role" defaultValue="consumer">{roles}</select></label>
          <label>Password<input required type="password" autoComplete="new-password" name="password" minLength={12} maxLength={256}/></label>
        </div>
        <div><button disabled={busy} className="btn primary">Provision</button></div>
      </form>
      {data.map(u=><article className="card spread" key={u.id}>
        <div><strong>{u.name}</strong> · {u.email}<p className="muted">{u.id}</p>
          <span className="row">{u.active?<CircleCheck size={16}/>:<CirclePause size={16}/>}{u.active?'Active':'Suspended'} · {roleNames[u.role]}</span>
        </div>
        {u.id!==user.id&&!u.email.endsWith('@demo.invalid')&&<form className="row" onSubmit={e=>{
          e.preventDefault()
          void change('/users/'+u.id,'PATCH',{role:new FormData(e.currentTarget).get('role')},'Role saved. Sessions revoked.')
        }}>
          <select name="role" defaultValue={u.role} aria-label={'Role for '+u.email}>{roles}</select>
          <button className="btn" disabled={busy}>Save role</button>
          <button type="button" className="btn" disabled={busy} onClick={()=>change('/users/'+u.id,'PATCH',{active:!u.active},'Access updated.')}>{u.active?'Suspend':'Reactivate'}</button>
        </form>}
      </article>)}
    </>}
    {data&&!Array.isArray(data)&&<>
      <form className="card stack" onSubmit={e=>{
        e.preventDefault()
        void change('/privacy','PUT',{days:Number(new FormData(e.currentTarget).get('days'))},'Retention window saved.')
      }}>
        <h2>Retention window</h2>
        <p>Expiry marks scans for manual deletion. Confirm each deletion after checking any retention obligations.</p>
        <label>Days from creation<input type="number" min={1} max={3650} name="days" required defaultValue={data.days??''}/></label>
        <div><button className="btn primary" disabled={busy}>Save window</button></div>
      </form>
      {!!data.pending&&<div role="alert" className="error">Unconfirmed object deletions · {data.pending}
        <button className="btn" disabled={busy} onClick={()=>change('/privacy/cleanup','POST',{},'Cleanup confirmed.')}>Retry cleanup</button>
      </div>}
      <p>Deletion includes revisions, linked complaint details, flags and images. Audit events remain. Shared image bytes remain until the last reference is removed.</p>
      {data.records.map(r=><article key={r.id} className="card spread">
        <div><strong>{r.id}</strong><p>{r.kind} · {formatDate(r.created_at)} · {r.status} {r.expired?'· Expired':''}</p></div>
        <button className="btn" disabled={busy||['queued','processing'].includes(r.status)} onClick={()=>{
          if(window.confirm('Permanently delete '+r.id+' including linked records ('+r.count+' scans) and images?'))
            void change('/privacy/'+r.id,'DELETE',{confirm:r.id,count:r.count},'Records deleted. Unshared image cleanup confirmed.')
        }}>Delete record & images</button>
      </article>)}
    </>}
  </section>
}

export {Audit}
