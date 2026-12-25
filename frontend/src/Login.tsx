import {useEffect, useRef, useState} from 'react'
import type {FormEvent} from 'react'
import {
  ArrowRight, ChevronRight, ClipboardCheck, Eye, EyeOff, Factory, FlaskConical,
  KeyRound, LockKeyhole, Mail, ScanLine, ShieldCheck, ShoppingBag, Store
} from 'lucide-react'
import {api, apiUrl, post} from './api'
import type {Role, User} from './api'

export function Brand(){
  return <span className="brand"><img src="/icon.svg" width="34" height="34" alt=""/>LabelSure</span>
}

// Fictional pack art, used only for the hero & empty-state illustration. Samples run through actual OCR.
export function Pack(){
  return <svg className="pack" viewBox="0 0 360 410" aria-hidden="true">
    <defs>
      <linearGradient id="cream">
        <stop stopColor="#e8d7b1"/><stop offset=".05" stopColor="#fff6d5"/><stop offset=".2" stopColor="#fffdf1"/><stop offset=".8" stopColor="#fff8de"/><stop offset="1" stopColor="#d8c499"/>
      </linearGradient>
      <linearGradient id="sea"><stop stopColor="#0B3336"/><stop offset=".35" stopColor="#087F75"/><stop offset=".75" stopColor="#066961"/><stop offset="1" stopColor="#0B3336"/></linearGradient>
      <pattern id="ridge" width="5" height="5" patternUnits="userSpaceOnUse"><path d="M0 0V5" stroke="#102A2A" opacity=".36" strokeWidth="2"/></pattern>
      <pattern id="code" width="13" height="13" patternUnits="userSpaceOnUse"><path d="M0 0V13M4 0V13M7 0V13M9 0V13" fill="none" stroke="#102A2A" strokeWidth="1.3"/></pattern>
      <path id="bag" d="M43 15H317L311 45Q334 196 314 325L318 359L323 386H37L44 359L46 339Q26 170 49 45Z"/>
      <clipPath id="sides"><use href="#bag"/></clipPath>
    </defs>
    <use href="#bag" fill="url(#cream)"/>
    <g clipPath="url(#sides)">
      <path fill="url(#sea)" d="M30 4H330V47Q155 58 30 44Z M30 215C135 170 226 300 331 219V410H30Z"/>
      <path fill="none" stroke="#C9F36B" strokeWidth="4" d="M30 209C135 164 226 294 331 213"/>
      <path fill="url(#ridge)" d="M30 14H330V41H30Z M30 360H330V400H30Z"/>
      <g fill="#0B3336" textAnchor="middle">
        <text x="180" y="83" fontSize="11" fontWeight="800" letterSpacing="3">SMALL BATCH</text>
        <text x="178" y="143" fontFamily="Georgia,serif" fontSize="71" fontWeight="bold" fontStyle="italic" letterSpacing="-4">Crisps</text>
        <text x="180" y="169" fontSize="13" fontWeight="800" letterSpacing="3">SEA SALT</text>
      </g>
      <g transform="translate(178 233) rotate(-12)">
        <ellipse rx="74" ry="10" cy="42" fill="#0B3336" opacity=".24"/>
        <path d="M-39 22Q-48 -16 3 -31Q47 -38 46 -4Q1 -20 -39 22" fill="#eb9a3a" stroke="#b8681f" strokeWidth="2"/>
        <path d="M-52 9Q-25 -38 33 -28Q56 -24 46 -5Q35 -23 0 23Z" fill="#ffdc7b"/>
        <path d="M-70 -2Q-42 -10 -3 14Q24 23 60 2Q56 43 0 44Q-49 44 -70 -2Z" fill="#ffbd4d" stroke="#d8872d" strokeWidth="2"/>
        <path d="M-70 -2Q-42 -10 -3 14Q24 23 60 2Q33 33 -7 22Q-34 4 -70 -2Z" fill="#ffed93"/>
        <path d="M-67 -34h5m47 -11h4m63 71h4m6 -42h4M-20 9h4m28 -21h2" stroke="#fff" strokeWidth="5"/>
      </g>
      <rect x="67" y="301" width="226" height="44" rx="5" fill="#FFFFFF"/>
      <text x="78" y="318" fill="#102A2A" fontSize="12" fontWeight="750">NET WT.   120 g</text>
      <text x="78" y="335" fill="#102A2A" fontSize="12" fontWeight="750">MRP    ₹40.00</text>
      <rect x="199" y="309" width="83" height="28" fill="url(#code)"/>
      <path d="M43 45L84 76L59 62L49 328L96 354L38 336M314 48L260 96L298 51L306 332L275 351L319 341" fill="white" opacity=".2"/>
    </g>
  </svg>
}

const roles = [
  {role: 'consumer', title: 'Consumer', desc: 'Scan a label, check evidence, or report an issue', Icon: ShoppingBag, featured: true},
  {role: 'manufacturer', title: 'Manufacturer', desc: 'Review package panels before dispatch', Icon: Factory, featured: false},
  {role: 'manufacturer', title: 'MSME', desc: 'Check small-batch declarations and MRP', Icon: Store, featured: false},
  {role: 'inspector', title: 'Legal Metrology Inspector', desc: 'Open the Needs review queue and flag cases', Icon: ClipboardCheck, featured: false},
  {role: 'maintainer', title: 'Administrator', desc: 'Manage rule versions and reference notes', Icon: ShieldCheck, featured: false},
] as const

export default function Login({onLogin,notice}:{onLogin:(u:User)=>void;notice:string}){
  const [demo,setDemo]=useState(false),[oidc,setOidc]=useState(false)
  const [show,setShow]=useState(false),[busy,setBusy]=useState(false)
  const [error,setError]=useState(notice)
  const [selectedRole,setSelectedRole]=useState<string>('')
  const emailRef=useRef<HTMLInputElement>(null)
  useEffect(()=>{api('/demo').then(d=>{setDemo(d.enabled);setOidc(d.oidc)}).catch(()=>setDemo(false))},[])

  async function signIn(role?:Role, event?:FormEvent<HTMLFormElement>, msme=false){
    event?.preventDefault()
    if(busy) return
    setBusy(true);setError('')
    try {
      const credentials=event?Object.fromEntries(new FormData(event.currentTarget)):
        role==='manufacturer'?{role,msme}:{role}
      if(event){
        const invalid=event.currentTarget.querySelector<HTMLInputElement>('input:invalid')
        if(invalid){
          setError(invalid.name==='email'?'Enter a valid email address.':'Enter your password.')
          invalid.focus()
          return
        }
      }
      onLogin(await post<User>(role?'/demo':'/login',credentials))
    }catch(e){setError((e as Error).message)}
    finally{setBusy(false)}
  }

  function handleRoleChoice(role:Role, title:string){
    setSelectedRole(title)
    if(demo){
      void signIn(role,undefined,title==='MSME')
    }else{
      emailRef.current?.focus()
    }
  }

  function startConsumerScan(){
    if(demo){
      void signIn('consumer')
    }else{
      setSelectedRole('Consumer')
      emailRef.current?.focus()
    }
  }

  return <div className="home-auth">
    <header className="home-topbar">
      <Brand/>
      <a className="btn small" href="#sign-in-form" onClick={e=>{e.preventDefault();emailRef.current?.focus()}}>Sign in</a>
    </header>

    <main className="home-main">
      <section className="scan-hero" aria-label="Package label scanner">
        <div className="scan-hero-copy">
          <span className="scan-hero-kicker"><ScanLine size={15}/> Preliminary label scanner</span>
          <h1>Scan a label</h1>
          <p>Capture the front and back of a package to read key declarations, inspect image evidence, and download a PDF report.</p>
          <div className="scan-hero-actions">
            <button type="button" className="btn lime" disabled={busy} onClick={startConsumerScan}>
              <ScanLine size={19}/> Scan a label
            </button>
            <button type="button" className="btn ghost-light" disabled={busy} onClick={()=>handleRoleChoice('manufacturer','Manufacturer')}>
              Review a package <ArrowRight size={16}/>
            </button>
          </div>
        </div>
        <div className="scan-hero-visual" aria-hidden="true">
          <div className="viewfinder">
            <Pack/>
            <i/><i/><i/><i/>
          </div>
        </div>
      </section>

      <div className="home-lower">
        <section className="role-section" aria-labelledby="roles-heading">
          <div className="role-section-head">
            <h2 id="roles-heading">Choose your workspace</h2>
            <p className="muted">
              {demo
                ? 'Demo mode is active. Select a role to open its workspace using sample images only.'
                : 'Select your role, then sign in with your account credentials.'}
            </p>
          </div>
          <div className="role-grid">
            {roles.map(({role,title,desc,Icon,featured})=><button
              type="button"
              key={title}
              disabled={busy}
              className={`role-card${featured?' featured':''}${selectedRole===title?' selected':''}`}
              onClick={()=>handleRoleChoice(role,title)}
            >
              <span className="role-icon"><Icon size={20}/></span>
              <span>
                <strong>{title}</strong>
                <span className="role-desc">{desc}</span>
              </span>
              <ChevronRight size={18} className="role-go"/>
            </button>)}
          </div>
          {demo && <small className="muted row"><FlaskConical size={14}/> Sample images only. Demo accounts are shared across sessions.</small>}
        </section>

        <section className="card signin-card" id="sign-in-form" aria-labelledby="signin-heading">
          <div>
            <h2 id="signin-heading">Sign in with email</h2>
            <p className="muted">{selectedRole ? `Continuing as ${selectedRole}` : 'Access your saved inspections and reports.'}</p>
          </div>
          <form noValidate onSubmit={e=>signIn(undefined,e)} className="stack">
            <label>Email address
              <span className="input-icon">
                <Mail/>
                <input ref={emailRef} name="email" aria-describedby={error?'login-error':undefined} type="email" required autoComplete="username" placeholder="name@company.com"/>
              </span>
            </label>
            <label>Password
              <span className="input-icon">
                <KeyRound/>
                <input name="password" aria-describedby={error?'login-error':undefined} type={show?'text':'password'} autoComplete="current-password" required placeholder="Enter your password"/>
                <button type="button" className="icon-btn" onClick={()=>setShow(!show)} aria-label={show?'Hide password':'Show password'}>{show?<EyeOff/>:<Eye/>}</button>
              </span>
            </label>
            {error && <div id="login-error" role="alert" className="error">{error}</div>}
            <button className="btn primary" disabled={busy}>Sign in <ArrowRight/></button>
            {oidc && <a className="btn" href={apiUrl('/oidc')}><ShieldCheck/> Sign in with organisation</a>}
          </form>
        </section>
      </div>
    </main>

    <footer className="auth-foot">
      <LockKeyhole size={15}/> Preliminary screening only — does not certify legal compliance. For account access, contact your administrator.
    </footer>
  </div>
}
