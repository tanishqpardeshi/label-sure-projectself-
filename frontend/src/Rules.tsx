import { useState, type FormEvent } from 'react'
import { Archive, ArrowRight, BookOpenCheck, ChevronDown, CircleCheck, CircleX, FilePenLine, FlaskConical, Plus, Save, ShieldCheck } from 'lucide-react'
import { api, CATEGORIES, DEMO, ORIGINS, post, type User } from './api'
import { formatDate, useData } from './data'
import ComplianceRegistry from './CompliancePanel'
import './review.css'

type Rule = {
  id:string; title:string; operator:string; severity:string; category:string; jurisdiction:string; origin:string
  exception:string; effective_from:string; effective_to:string; source:string; clause:string
  threshold:number|null; inputs:string[]; tests:string[]; reason:string; correction:string
}
type Pack = { version:number; mode:'demo'; threshold:number; rules:Rule[] }
type Version = {
  version:number; state:'draft'|'published'|'archived'; pack:Pack; reviewer:string; reviewer_note:string
  created_at:string; published_at:string; digest:string
}
type Result = { valid:boolean; errors:string[]; fixtures:{name:string; passed:boolean; expected:string; actual:string}[] }

function State({state}:{state:Version['state']}) {
  const Icon = state === 'draft' ? FilePenLine : state === 'published' ? CircleCheck : Archive
  return <span className="rv-tag" data-state={state==='published' ? 'pass' : 'info'}><Icon size={14}/>{state}</span>
}

function FixtureLog({result}:{result:Result}) {
  return <div className="rv-ladder" role="status">
    <div className="rv-line">
      <span className="rv-tag" data-state={result.valid ? 'pass':'fail'}>
        {result.valid ? <CircleCheck size={15}/> : <CircleX size={15}/>}{result.valid?'Validation passed':'Validation failed'}
      </span>
      {result.fixtures.length>0 && <small>{result.fixtures.filter(f=>f.passed).length} of {result.fixtures.length} fixtures passed</small>}
    </div>
    {result.errors.map((msg,i)=><p className="error" key={i}>{msg}</p>)}
    {result.fixtures.length>0 && <details>
      <summary>Fixture results</summary>
      <div className="rv-ladder">
        {result.fixtures.map(f=><div className="rv-spread" key={f.name}>
          <small>{f.name} · expected {f.expected}</small>
          <span className="rv-tag" data-state={f.passed?'pass':'fail'}>
            {f.passed?<CircleCheck size={14}/>:<CircleX size={14}/>}{f.actual}
          </span>
        </div>)}
      </div>
    </details>}
  </div>
}

function diff(previous:Pack, next:Pack) {
  const changes: {label:string; before:string; after:string}[] = []
  function compare(label:string, a:unknown, b:unknown) {
    const render = (v:unknown) => v===null ? 'Inherit' : v==='' ? 'None' : String(v)
    if (JSON.stringify(a)!==JSON.stringify(b)) changes.push({label,before:render(a),after:render(b)})
  }
  compare('Default threshold',previous.threshold,next.threshold)
  for (const rule of next.rules) {
    const old=previous.rules.find(r=>r.id===rule.id)
    if (!old) compare(rule.id,'',rule.title)
    else (Object.keys(rule) as (keyof Rule)[]).forEach(key=>
      compare(rule.id + ' · ' + key.replaceAll('_',' '),old[key],rule[key]))
  }
  for(const old of previous.rules) if(!next.rules.some(r=>r.id===old.id))compare(old.id,old.title,'')
  return changes
}

function Definition({ rule, change, disabled, threshold }: { rule:Rule; change:(patch:Partial<Rule>)=>void; disabled:boolean; threshold:number }) {
  return <div className="rv-ladder">
    <dl className="rv-dl">
      <dt>Operator</dt><dd>{rule.operator.replaceAll('_',' ')}</dd>
      <dt>Required inputs</dt><dd>{rule.inputs.map(k=>k.replaceAll('_',' ')).join(', ')}</dd>
      <dt>Reference</dt><dd>{rule.source} · {rule.clause}</dd>
      <dt>Fixtures</dt><dd>{rule.tests.join(', ')}</dd>
    </dl>
    <fieldset disabled={disabled} className="rv-ladder rv-fields">
      <label>Title<input required maxLength={120} value={rule.title} onChange={e=>change({title:e.target.value})}/></label>
      <div className="rv-split">
        <label>Category<select value={rule.category} onChange={e=>change({category:e.target.value})}>
          <option value="*">All categories</option>
          {CATEGORIES.filter(c=>c!=='Unknown').map(c=><option key={c}>{c}</option>)}
        </select></label>
        <label>Origin<select value={rule.origin} onChange={e=>change({origin:e.target.value})}>
          <option value="*">All origins</option>
          {ORIGINS.filter(c=>c!=='unknown').map(c=><option key={c}>{c}</option>)}
        </select></label>
        <label>Jurisdiction<select value={rule.jurisdiction} onChange={e=>change({jurisdiction:e.target.value})}>
          <option value="*">Any</option><option value="IN">India</option>
        </select></label>
        <label>Minimum confidence<input type="number" min={0} max={1} step="any"
          value={rule.threshold ?? ''} placeholder={'Inherit ' + threshold}
          onChange={e=>change({threshold:e.target.value===''?null:e.target.valueAsNumber})}/></label>
        <label>Effective from<input type="date" required value={rule.effective_from} onChange={e=>change({effective_from:e.target.value})}/></label>
        <label>Effective through<input type="date" value={rule.effective_to} onChange={e=>change({effective_to:e.target.value})}/></label>
      </div>
      <label>Exclude on matching exception
        <input maxLength={120} placeholder="No exception" value={rule.exception} onChange={e=>change({exception:e.target.value})}/>
      </label>
      <label>Finding rationale<textarea required maxLength={500} value={rule.reason} onChange={e=>change({reason:e.target.value})}/></label>
      <label>Suggested action<textarea required maxLength={500} value={rule.correction} onChange={e=>change({correction:e.target.value})}/></label>
    </fieldset>
  </div>
}

function Editor({row,previous,user,reload}:{row:Version;previous?:Version;user:User;reload:(version:number)=>void}) {
  const [pack,setPack]=useState(row.pack)
  const [saved,setSaved]=useState(row)
  const [result,setResult]=useState<Result>()
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [note,setNote]=useState('')
  const [checked,setChecked]=useState(false)
  const editable=row.state==='draft'
  const changed=JSON.stringify(saved.pack)!==JSON.stringify(pack)
  const changes=previous ? diff(previous.pack,pack) : []
  const path='/rules/'+row.version
  function edit(next:Pack) {
    setPack(next)
    setResult(undefined)
    setChecked(false)
    setNotice('')
  }
  async function execute(action: 'validate'|'save'|'publish') {
    setBusy(true)
    setError(''); setNotice('')
    try {
      if (action==='publish') {
        const published=await post<Version>(path+'/publish',{reviewer_note:note,expected_digest:saved.digest})
        reload(published.version)
      } else {
        const report=await post<Result>(path+'/validate',{pack})
        setResult(report)
        if(action==='save' && report.valid){
          const response=await api<Version>(path,{method:'PUT',body:JSON.stringify({pack,expected_digest:saved.digest})})
          setSaved(response);setPack(response.pack);setChecked(false)
          setNotice('Draft saved.')
          reload(row.version)
        }
      }
    } catch(e){setError((e as Error).message)}
    finally{setBusy(false)}
  }
  function publish(e:FormEvent) {
    e.preventDefault()
    if(checked && !changed && result?.valid)void execute('publish')
  }
  return <div className="rv-ladder">
    <section className="card rv-ladder">
      <div className="rv-spread">
        <h2>Demo rules v{row.version}</h2>
        <State state={row.state}/>
      </div>
      <p className="rv-meta">Created {formatDate(row.created_at)}</p>
      {row.published_at && <div className="rv-tint">
        <p className="rv-line"><ShieldCheck size={16}/>Published by {row.reviewer} · {formatDate(row.published_at)}</p>
        {row.reviewer_note && <p>{row.reviewer_note}</p>}
      </div>}
      <div className="rv-spread">
        <span className="rv-grow">Default minimum OCR confidence <small>(inclusive)</small></span>
        <input className="rv-score" aria-label="Default minimum OCR confidence" type="number" min={0} max={1} step="any" required
          disabled={!editable||busy} value={Number.isNaN(pack.threshold)?'':pack.threshold} onChange={e=>edit({...pack,threshold:e.target.valueAsNumber})}/>
      </div>
      <p className="rv-meta">Only registered synthetic checks can run. Each check can override the default confidence threshold.</p>
    </section>
    <div className="card rv-flat rv-list">
      {pack.rules.map((rule,i)=><details key={rule.id}>
        <summary>
          <span className="rv-grow">{rule.title||rule.id}<small>{rule.id} · {rule.severity} · threshold {rule.threshold??pack.threshold}</small></span>
          <ChevronDown/>
        </summary>
        <Definition rule={rule} disabled={!editable||busy} threshold={pack.threshold} change={patch=>edit({
          ...pack,rules:pack.rules.map((r,j)=>i===j?{...r,...patch}:r)
        })}/>
      </details>)}
    </div>
    <section className="card rv-ladder">
      {previous && <>
        <h3>Changes from v{previous.version}</h3>
        {!changes.length && <p className="rv-meta">No rule changes.</p>}
        {changes.map(change=><div className="rv-tint" key={change.label}>
          <small>{change.label}</small>
          <div className="rv-line"><del>{change.before}</del><ArrowRight size={14}/><ins>{change.after}</ins></div>
        </div>)}
      </>}
      <div className="rv-actions">
        <button className="btn" disabled={busy} onClick={()=>execute('validate')}><FlaskConical size={16}/>Validate & test</button>
        {editable && <button className="btn primary" disabled={busy} onClick={()=>execute('save')}><Save size={16}/>Save draft</button>}
        {changed && <span className="rv-meta">Unsaved changes</span>}
      </div>
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      {result && <FixtureLog result={result}/>}
      {editable && (!result?.valid || changed) && <p className="rv-meta">Validate the saved version before approval.</p>}
      {editable && result?.valid && !changed && <form className="rv-ladder rv-separate" onSubmit={publish}>
        <h3>Approve demo version {row.version}</h3>
        <p className="rv-meta">{user.name} will be recorded as the reviewer. Only new submissions will use this version.</p>
        <label>Approval note<textarea maxLength={1000} required value={note} onChange={e=>setNote(e.target.value)}/></label>
        <label className="rv-option"><input type="checkbox" required checked={checked} onChange={e=>setChecked(e.target.checked)}/>
          I reviewed the changes and test results.</label>
        <div><button className="btn primary" disabled={busy||!checked||!note.trim()}><BookOpenCheck size={16}/>Publish v{row.version}</button></div>
      </form>}
    </section>
  </div>
}

export default function Rules({user}:{user:User}) {
  const {data,error,refresh}=useData<Version[]>('/rules')
  const [selected,setSelected]=useState<number>()
  const [issue,setIssue]=useState('')
  const [busy,setBusy]=useState(false)
  const current=data?.find(v=>v.version===selected) || data?.[0]
  const previous=current && data?.find(v=>v.version<current.version && v.state!=='draft')
  const draft=data?.find(v=>v.state==='draft')
  function reload(v:number){setSelected(v);refresh()}
  async function create(){
    setIssue(''); setBusy(true)
    try { reload((await post<Version>('/rules')).version) }
    catch(e){setIssue((e as Error).message)}
    finally{setBusy(false)}
  }
  const [view,setView]=useState<'demo'|'registry'>('demo')
  const published = data?.find(v=>v.state==='published')
  if (user.role!=='maintainer') return <p role="alert" className="error">Administrator access required.</p>
  return <div className="rv">
    <div className="rv-spread">
      <div>
        <div className="rv-label">Rule administration</div>
        <h1>Rule library</h1>
        <p className="rv-demo">{DEMO}</p>
      </div>
      <div className="rv-actions">
        <button className={view==='demo'?'btn primary':'btn'} onClick={()=>setView('demo')}>Demo rules</button>
        <button className={view==='registry'?'btn primary':'btn'} onClick={()=>setView('registry')}>Draft registry (R-01–R-13)</button>
        {view==='demo' && data && !draft && <button className="btn primary" disabled={busy} onClick={create}><Plus size={17}/>New draft</button>}
      </div>
    </div>
    {view==='registry' ? <ComplianceRegistry user={user}/> : <>
    {data && <div className="rv-rule-summary-bar">
      <div className="rv-rule-stat">
        <span className="rv-meta">Active published version</span>
        <strong>{published ? `v${published.version}` : 'None'}</strong>
      </div>
      <div className="rv-rule-stat">
        <span className="rv-meta">Pending draft</span>
        <strong>{draft ? `v${draft.version}` : 'No draft open'}</strong>
      </div>
      <div className="rv-rule-stat">
        <span className="rv-meta">Total versions</span>
        <strong>{data.length}</strong>
      </div>
    </div>}
    <p className="rv-meta">Reviewed screening is disabled. No approved Legal Metrology rule set is installed.</p>
    {(issue||error) && <p className="error" role="alert">{issue||error} <button className="rv-link" onClick={()=>{setIssue('');refresh()}}>Reload</button></p>}
    {!data&&!error&&<p role="status" className="muted">Loading rule versions…</p>}
    {data&&!data.length&&<p className="card">No versions yet. Create a draft to begin.</p>}
    {data && current && <div className="rv-layout rv-editor">
      <aside className="rv-ladder">
        <h2>Version history</h2>
        <div className="card rv-flat rv-list">
          {data.map(v=><button key={v.version} className="rv-version" aria-pressed={current.version===v.version} onClick={()=>setSelected(v.version)}>
            <span className="rv-spread"><strong>v{v.version}</strong><State state={v.state}/></span>
            <small>{formatDate(v.created_at)}</small>
          </button>)}
        </div>
      </aside>
      <Editor key={current.version+current.state} user={user} row={current} previous={previous} reload={reload}/>
    </div>}
    </>}
  </div>
}
