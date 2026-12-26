import '@fontsource-variable/inter'
import '@fontsource-variable/manrope'
import '@fontsource-variable/noto-sans-devanagari'
import './style.css'
import {Component, lazy, Suspense, useEffect, useRef, useState} from 'react'
import type {ReactNode} from 'react'
import {createRoot} from 'react-dom/client'
import {Activity, BookOpen, Bell, Boxes, ChartNoAxesCombined, ChevronDown, CircleUser, ClipboardCheck, FlaskConical, LayoutDashboard, LoaderCircle, LogOut, Menu, MessageSquareWarning, Plug, ScrollText, X} from 'lucide-react'
import {api, ApiError, DEMO, go, post, roleNames} from './api'
import type {User} from './api'
import {useData} from './data'
import Login,{Brand} from './Login'
import {Notifications,Profile,Readiness} from './Account'
import type {Alert} from './Account'
import Workspace,{Detail} from './Workspace'
import Intake from './Intake'
const Operations = lazy(()=>import('./Operations'))
const Special = lazy(()=>import('./Special'))
const Review = lazy(()=>import('./Review'))
const India = lazy(()=>import('./India'))
const Admin = lazy(()=>import('./Admin'))
const Audit = lazy(()=>import('./Admin').then(m=>({default:m.Audit})))
const Rules = lazy(()=>import('./Rules'))
const DatasetReview = lazy(()=>import('./DatasetReview'))

const routes = {
  users:['Users',CircleUser],audit:['Audit',ScrollText],privacy:['Privacy',ClipboardCheck],
  dataset:['Dataset',ClipboardCheck],
  india:['India rules',BookOpen], workspace:['Workspace',LayoutDashboard], review:['Review queue',ClipboardCheck],
  batches:['Batches',Boxes], analytics:['Analytics',ChartNoAxesCombined], partners:['Partners',Plug],
  complaints:['Complaints',MessageSquareWarning], rules:['Rule library',ScrollText],
  readiness:['Readiness',Activity], profile:['Profile',CircleUser], notifications:['Notifications',Bell]
} as const
type Tab=keyof typeof routes
const nav:Record<User['role'],Tab[]>={
  manufacturer:['workspace','batches','analytics','partners','india'],
  inspector:['workspace','review','batches','analytics','partners','complaints','india'],
  consumer:['complaints','india'],
  maintainer:['rules','dataset','users','audit','privacy','analytics','readiness','india']
}
class ErrorBoundary extends Component<{children:ReactNode},{failed:boolean}> {
  state={failed:false}
  static getDerivedStateFromError(){return {failed:true}}
  render(){return this.state.failed?<div className="card stack" role="alert"><h2>This view couldn’t load</h2><p>Reload to check your saved records.</p><div><button className="btn" onClick={()=>location.reload()}>Reload</button></div></div>:this.props.children}
}
function Loading(){return <div role="status" className="loading"><LoaderCircle className="spin"/> Loading…</div>}

function App(){
  const [user,setUser]=useState<User|null|undefined>()
  const [notice,setNotice]=useState('')
  useEffect(()=>{
    function expired(){setUser(null);setNotice('Sign in again to continue.')}
    window.addEventListener('session-expired',expired)
    api<User>('/me').then(setUser).catch(e=>{setUser(null);setNotice(e instanceof ApiError && e.status===401?'':e.message)})
    return ()=>window.removeEventListener('session-expired',expired)
  },[])
  function handleLogin(nextUser:User){
    setUser(nextUser)
  }
  if(user===undefined)return <Loading/>
  if(!user)return <Login onLogin={handleLogin} notice={notice}/>
  return <Shell user={user} setUser={setUser} signOut={()=>{setNotice('');setUser(null);location.hash=''}}/>
}
function Shell({user,setUser,signOut}:{user:User;setUser:(u:User)=>void;signOut:()=>void}){
  const [hash,setHash]=useState(location.hash)
  const [open,setOpen]=useState(false),[profile,setProfile]=useState(false)
  const [error,setError]=useState('')
  const account=useRef<HTMLDivElement>(null)
  const main=useRef<HTMLElement>(null)
  const {data:alerts,error:alertError,refresh}=useData<Alert[]>('/notifications',15000)
  const unread=alerts?.filter(x=>!x.read).length||0
  const tabs=nav[user.role]
  const [raw,id]=hash.replace(/^#\/?/,'').split('/')
  const page=(!raw||raw==='home')?tabs[0]:raw
  useEffect(()=>{
    if(!raw||raw==='home'){
      history.replaceState(null,'','#'+page)
      setHash(location.hash)
    }
  },[raw,page])
  const isStaff=tabs.includes('workspace')

  useEffect(()=>{
    const redirect=()=>{setHash(location.hash);setOpen(false);setProfile(false);setError('');window.scrollTo(0,0);main.current?.focus()}
    const outside=(event:MouseEvent)=>{if (!account.current?.contains(event.target as Node))setProfile(false)}
    const escape=(event:KeyboardEvent)=>{if(event.key==='Escape'){setOpen(false);setProfile(false)}}
    window.addEventListener('hashchange',redirect)
    document.addEventListener('mousedown',outside)
    window.addEventListener('keydown',escape)
    return ()=>{window.removeEventListener('hashchange',redirect);document.removeEventListener('mousedown',outside);window.removeEventListener('keydown',escape)}
  },[])
  useEffect(()=>{document.title=(Object.hasOwn(routes,page)?routes[page as Tab][0]:page[0].toUpperCase()+page.slice(1))+' · LabelSure'},[page])
  async function logout(){try{await post('/logout');signOut()}catch(e){setError((e as Error).message)}}
  function route(){
    if(id&&!/^[a-zA-Z0-9_-]+$/.test(id))return <p className="error">Invalid record identifier.</p>
    if(page==='profile')return <Profile user={user} save={setUser}/>
    if(page==='notifications')return <Notifications alerts={alerts} error={alertError} refresh={refresh}/>
    if(page==='analysis'&&id&&(isStaff||user.role==='consumer'))return <Detail id={id} user={user}/>
    if(page==='new'&&isStaff)return <Intake parentId={id}/>
    if((page==='nutrition'||page==='scale')&&id&&isStaff)return <Special {...{page,user,go,id}}/>
    if(tabs.includes(page as Tab)){
      switch(page) {
        case 'india':return <India user={user} go={go}/>
        case 'workspace':return <Workspace user={user}/>
        case 'readiness':return <Readiness/>
        case 'batches':case 'partners':case 'analytics':return <Operations {...{page,user,go,id}}/>
        case 'complaints':return <Special {...{page,user,go,id}}/>
        case 'review':return <Review {...{page,user,go,id}}/>
        case 'users':case 'privacy':return <Admin page={page} user={user}/>
        case 'dataset':return <DatasetReview/>
        case 'audit':return <Audit/>
        case 'rules':return <Rules {...{page,user,go,id}}/>
      }
    }
    return <div className="stack"><h1>This page is unavailable</h1><a href={'#'+tabs[0]}>Back to {routes[tabs[0]][0]}</a></div>
  }
  return <>
    <a className="skip" href="#main" onClick={e=>{e.preventDefault();main.current?.focus()}}>Skip to content</a>
    <header className="top">
      <div className="top-inner">
        <button className="icon-btn nav-trigger" aria-expanded={open} aria-label="Navigation" onClick={()=>setOpen(!open)}>{open?<X/>:<Menu/>}</button>
        <a className="home-link" href={'#'+tabs[0]}><Brand/></a>
        <nav aria-label="Workspace" className={open?'open':''}>
          {tabs.map(key=>{
            const [label,Icon]=routes[key]
            const selected=key===page||(key==='workspace'&&['analysis','nutrition','scale','new'].includes(page))
            return <a href={'#'+key} key={key} aria-current={selected?'page':undefined} onClick={()=>setOpen(false)}><Icon/>{label}</a>
          })}
        </nav>
        <a href="#notifications" aria-label={'Notifications, '+unread+' unread'} className="icon-btn bell"><Bell/>{!!unread&&<span/>}</a>
        <div ref={account} className="account">
          <button aria-label="Account menu" className="account-btn" onClick={()=>setProfile(!profile)} aria-expanded={profile}>
            <span className="avatar">{user.name.trim().split(/\s+/).slice(0,2).map(s=>s[0]).join('')}</span>
            <span className="identity">{user.name}<small>{roleNames[user.role]}</small></span><ChevronDown size={15}/>
          </button>
          {profile&&<div className="account-dropdown card">
            <strong>{user.name}</strong><div className="role-label">{roleNames[user.role]}</div><small className="muted">{user.email}</small>
            <a href="#profile" onClick={()=>setProfile(false)}><CircleUser/> Profile & settings</a>
            <button onClick={logout}><LogOut/> Sign out</button>
            {error&&<div className="error" role="alert">{error}</div>}
          </div>}
        </div>
      </div>
    </header>
    <main className="content" ref={main} id="main" tabIndex={-1}>
      <ErrorBoundary key={hash}><Suspense fallback={<Loading/>}>{route()}</Suspense></ErrorBoundary>
    </main>
    <footer className="shell-footer"><span><FlaskConical size={15}/>{DEMO}</span><a href="#profile">Give feedback</a></footer>
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
if(import.meta.env.PROD && 'serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(()=>{})
