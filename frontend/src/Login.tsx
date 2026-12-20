import {useEffect, useState} from 'react'
import type {FormEvent} from 'react'
import {ArrowRight, Check, ClipboardCheck, Eye, EyeOff, Factory, FlaskConical, KeyRound, LockKeyhole, Mail, ShieldCheck, ShoppingBag, Store} from 'lucide-react'
import {api, post} from './api'
import type {Role, User} from './api'

export function Brand(){
  return <span className="brand"><img src="/icon.svg" width="38" height="38" alt=""/>LabelSure</span>
}

// Fictional pack art, used only for the sign-in illustration. Samples run through actual OCR.
export function Pack(){
  return <svg className="pack" viewBox="0 0 360 410" aria-hidden="true">
    <defs>
      <linearGradient id="cream">
        <stop stopColor="#e8d7b1"/><stop offset=".05" stopColor="#fff6d5"/><stop offset=".2" stopColor="#fffdf1"/><stop offset=".8" stopColor="#fff8de"/><stop offset="1" stopColor="#d8c499"/>
      </linearGradient>
      <linearGradient id="sea"><stop stopColor="#04524e"/><stop offset=".32" stopColor="#128775"/><stop offset=".75" stopColor="#067264"/><stop offset="1" stopColor="#03514e"/></linearGradient>
      <pattern id="ridge" width="5" height="5" patternUnits="userSpaceOnUse"><path d="M0 0V5" stroke="#242c2d" opacity=".46" strokeWidth="2"/></pattern>
      <pattern id="code" width="13" height="13" patternUnits="userSpaceOnUse"><path d="M0 0V13M4 0V13M7 0V13M9 0V13" fill="none" stroke="#113634" strokeWidth="1.3"/></pattern>
      <path id="bag" d="M43 15H317L311 45Q334 196 314 325L318 359L323 386H37L44 359L46 339Q26 170 49 45Z"/>
      <clipPath id="sides"><use href="#bag"/></clipPath>
    </defs>
    <use href="#bag" fill="url(#cream)"/>
    <g clipPath="url(#sides)">
      <path fill="url(#sea)" d="M30 4H330V47Q155 58 30 44Z M30 215C135 170 226 300 331 219V410H30Z"/>
      <path fill="none" stroke="#f5bd55" strokeWidth="4" d="M30 209C135 164 226 294 331 213"/>
      <path fill="url(#ridge)" d="M30 14H330V41H30Z M30 360H330V400H30Z"/>
      <g fill="#073f3a" textAnchor="middle">
        <text x="180" y="83" fontSize="11" fontWeight="800" letterSpacing="3">SMALL BATCH</text>
        <text x="178" y="143" fontFamily="Georgia,serif" fontSize="71" fontWeight="bold" fontStyle="italic" letterSpacing="-4">Crisps</text>
        <text x="180" y="169" fontSize="13" fontWeight="800" letterSpacing="3">SEA SALT</text>
      </g>
      <g transform="translate(178 233) rotate(-12)">
        <ellipse rx="74" ry="10" cy="42" fill="#00322d" opacity=".24"/>
        <path d="M-39 22Q-48 -16 3 -31Q47 -38 46 -4Q1 -20 -39 22" fill="#eb9a3a" stroke="#b8681f" strokeWidth="2"/>
        <path d="M-52 9Q-25 -38 33 -28Q56 -24 46 -5Q35 -23 0 23Z" fill="#ffdc7b"/>
        <path d="M-70 -2Q-42 -10 -3 14Q24 23 60 2Q56 43 0 44Q-49 44 -70 -2Z" fill="#ffbd4d" stroke="#d8872d" strokeWidth="2"/>
        <path d="M-70 -2Q-42 -10 -3 14Q24 23 60 2Q33 33 -7 22Q-34 4 -70 -2Z" fill="#ffed93"/>
        <path d="M-67 -34h5m47 -11h4m63 71h4m6 -42h4M-20 9h4m28 -21h2" stroke="#fff" strokeWidth="5"/>
      </g>
      <rect x="67" y="301" width="226" height="44" rx="5" fill="#fffbe4"/>
      <text x="78" y="318" fill="#103f3a" fontSize="12" fontWeight="750">NET WT.   120 g</text>
      <text x="78" y="335" fill="#103f3a" fontSize="12" fontWeight="750">MRP    ₹40.00</text>
      <rect x="199" y="309" width="83" height="28" fill="url(#code)"/>
      <path d="M43 45L84 76L59 62L49 328L96 354L38 336M314 48L260 96L298 51L306 332L275 351L319 341" fill="white" opacity=".22"/>
    </g>
  </svg>
}

const roles = [
  ['manufacturer', 'Manufacturer', Factory],
  ['manufacturer', 'MSME', Store],
  ['consumer','Consumer', ShoppingBag],
  ['maintainer','Administrator', ShieldCheck],
  ['inspector','Legal Metrology Inspector', ClipboardCheck],
] as const

export default function Login({onLogin,notice}:{onLogin:(u:User)=>void;notice:string}){
  const [demo,setDemo]=useState(false),[oidc,setOidc]=useState(false)
  const [show,setShow]=useState(false),[busy,setBusy]=useState(false)
  const [error,setError]=useState(notice)
  useEffect(()=>{api('/demo').then(d=>{setDemo(d.enabled);setOidc(d.oidc)}).catch(()=>setDemo(false))},[])
  async function signIn(role?:Role, event?:FormEvent<HTMLFormElement>, msme=false){
    event?.preventDefault()
    if(busy) return
    setBusy(true);setError('')
    try {
      const credentials=event?Object.fromEntries(new FormData(event.currentTarget)):
        role==='manufacturer'?{role,msme}:{role}
      onLogin(await post<User>(role?'/demo':'/login',credentials))
    }catch(e){setError((e as Error).message)}
    finally{setBusy(false)}
  }
  return <main className="auth">
    <section className="auth-form">
      <Brand/>
      <div className="auth-body">
        <h1>Sign in</h1>
        <p className="muted">Access your package inspection workspace.</p>
        <form onSubmit={e=>signIn(undefined,e)} className="stack">
          <label>Email address<span className="input-icon"><Mail/><input name="email" type="email" required autoComplete="username" placeholder="name@company.com"/></span></label>
          <label>Password<span className="input-icon"><KeyRound/><input name="password" type={show?'text':'password'} autoComplete="current-password" required placeholder="Enter your password"/>
            <button type="button" className="icon-btn" onClick={()=>setShow(!show)} aria-label={show?'Hide password':'Show password'}>{show?<EyeOff/>:<Eye/>}</button></span></label>
          {error&&<div role="alert" className="error">{error}</div>}
          <button className="btn primary" disabled={busy}>Sign in <ArrowRight/></button>
          {oidc&&<a className="btn" href="/api/oidc"><ShieldCheck/> Sign in with organisation</a>}
        </form>
        {demo&&<section className="demo-logins">
          <h2><FlaskConical/> Choose a demo role</h2>
          <p className="muted">Use sample images only. Demo accounts are shared.</p>
          <div>{roles.map(([role,title,Icon])=><button className="btn" key={title} disabled={busy} onClick={()=>signIn(role,undefined,title==='MSME')}><Icon/>{title}</button>)}</div>
        </section>}
      </div>
      <div className="auth-foot"><LockKeyhole size={15}/> For access or a password reset, contact your administrator.</div>
    </section>
    <section className="auth-visual" aria-label="Illustrative label inspection">
      <div className="showcase">
        <div className="artwork"><Pack/>
          <i/><i/><i/><i/>
          <span className="evidence-label quantity"><Check/><span>Net quantity<b>120 g</b></span></span>
          <span className="evidence-label price"><Check/><span>MRP<b>₹40.00</b></span></span>
        </div>
        <h2>From package label<br/>to <em>proof.</em></h2>
        <p>Read declarations, inspect the evidence<br/>and keep a record of every check.</p>
      </div>
    </section>
  </main>
}
