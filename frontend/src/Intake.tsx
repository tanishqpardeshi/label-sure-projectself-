import {useEffect,useRef,useState} from 'react'
import type {FormEvent} from 'react'
import {
  ArrowLeft,Camera,CameraOff,Check,Crop,FlaskConical,ImagePlus,LoaderCircle,
  RotateCw,Save,ScanLine,Sparkles,Trash2,Upload,X
} from 'lucide-react'
import {api,apiUrl,CATEGORIES,DEMO,DISCLAIMER,go,ORIGINS,post,type Analysis,type ImageAsset} from './api'
import {useData} from './data'

type Shot={file:File;url:string;panel:string;rotation:number;w:number;h:number;crop:number[]|null}
const primarySlots=[
  {panel:'Front',label:'Front',hint:'Brand, product name, net qty',optional:false},
  {panel:'Back',label:'Back',hint:'MRP, dates, manufacturer',optional:false},
  {panel:'Side',label:'Side',hint:'Barcode, ingredients, extra text',optional:true},
] as const
const sides=['Front','Back','Left','Right','Top','Bottom','Side','Other']

export function CameraDialog({accept,uploadFallback,close,panelLabel}:{
  accept:(photo:File)=>void
  uploadFallback?:(files:File[])=>void
  close:()=>void
  panelLabel?:string
}){
  const dialog=useRef<HTMLDialogElement>(null)
  const video=useRef<HTMLVideoElement>(null)
  const [error,setError]=useState('')
  const [photo,setPhoto]=useState<{file:File;url:string}>()
  const [ready,setReady]=useState(false)

  useEffect(()=>{
    const modal=dialog.current!
    modal.showModal()
    let stream:MediaStream|undefined
    let mounted=true
    function stop(){stream?.getTracks().forEach(t=>t.stop())}
    async function start(){
      if(!navigator.mediaDevices?.getUserMedia){
        setError('Camera access is not available in this browser. Upload a saved photo instead.')
        return
      }
      try {
        stream=await navigator.mediaDevices.getUserMedia({
          video:{facingMode:{ideal:'environment'},width:{ideal:2560}},
          audio:false
        })
        if(!mounted){stop();return}
        if(video.current) video.current.srcObject=stream
      }catch(err){
        const name=(err as DOMException)?.name
        if(name==='NotAllowedError'||name==='PermissionDeniedError'){
          setError('Camera permission was denied. Allow camera access in your browser settings, or upload a photo instead.')
        }else if(name==='NotFoundError'||name==='DevicesNotFoundError'){
          setError('No camera was detected on this device. Upload a photo from your files instead.')
        }else{
          setError('Could not start the camera. Close this dialog or upload a saved photo instead.')
        }
      }
    }
    void start()
    return ()=>{mounted=false;stop();modal.close()}
  },[])

  useEffect(()=>()=>{if(photo)URL.revokeObjectURL(photo.url)},[photo])

  function capture(){
    const v=video.current
    if(!v||!v.videoWidth)return
    const canvas=document.createElement('canvas')
    canvas.width=v.videoWidth;canvas.height=v.videoHeight
    canvas.getContext('2d')?.drawImage(v,0,0)
    canvas.toBlob(blob=>{
      if(!blob){setError('Capture failed. Retake the photo or upload a file instead.');return}
      setPhoto({
        file:new File([blob],`${(panelLabel||'panel').toLowerCase()}-${Date.now()}.jpg`,{type:'image/jpeg'}),
        url:URL.createObjectURL(blob)
      })
    },'image/jpeg',.96)
  }

  return <dialog ref={dialog} className="camera card" aria-label={`Capture ${panelLabel||'package'} panel`} onCancel={close}>
    <div className="stack">
      <div className="spread">
        <h2>{panelLabel ? `Take ${panelLabel} photo` : 'Take photo'}</h2>
        <button type="button" className="icon-btn" onClick={close} aria-label="Close camera"><X/></button>
      </div>

      {error ? <div className="camera-fallback" role="alert">
        <span className="camera-fallback-icon"><CameraOff size={24}/></span>
        <strong>Camera unavailable</strong>
        <p>{error}</p>
        <div className="row">
          {uploadFallback && <label className="btn primary picker">
            <Upload size={17}/> Upload photos instead
            <input type="file" autoFocus multiple accept="image/jpeg,image/png" aria-label="Upload photos instead of using camera"
              onChange={e=>{
                const chosen=Array.from(e.target.files||[])
                e.target.value=''
                if(chosen.length){uploadFallback(chosen);close()}
              }}/>
          </label>}
          <button type="button" className="btn" onClick={close}>Close</button>
        </div>
      </div> : <>
        <p className="muted">Align one panel inside the lime guides. Hold steady to keep small text sharp.</p>
        <div className="camera-frame">
          <video ref={video} autoPlay playsInline muted hidden={!!photo} onCanPlay={()=>setReady(true)}/>
          {photo ? <img src={photo.url} alt="Review captured panel"/> :
            <div className="camera-guides" aria-hidden="true"><i/><i/><i/><i/></div>}
        </div>
        {photo ? <div className="capture-actions-bar">
          <button type="button" className="btn" onClick={()=>setPhoto(undefined)}>Retake</button>
          <button type="button" className="btn primary" onClick={()=>accept(photo.file)}><Check/> Use photo</button>
        </div> : <div className="capture-actions-bar">
          {uploadFallback ? <label className="btn picker">
            <Upload size={17}/> Upload instead
            <input type="file" multiple accept="image/jpeg,image/png"
              onChange={e=>{
                const chosen=Array.from(e.target.files||[])
                e.target.value=''
                if(chosen.length){uploadFallback(chosen);close()}
              }}/>
          </label> : <button type="button" className="btn" onClick={close}>Cancel</button>}
          <button type="button" className="btn lime" disabled={!ready} onClick={capture}><Camera/> Capture</button>
        </div>}
      </>}
    </div>
  </dialog>
}

function ShotPreview({shot}:{shot:Shot}){
  const {rotation,w,h,crop}=shot
  const swap=rotation%180!==0
  const [left,top,right,bottom]=crop||[0,0,0,0]
  return <div className="slot-thumb-box">
    <img alt={shot.file.name} src={shot.url}
      style={{
        width:(swap?100*(h/w):100)+'%',
        height:(swap?100*(w/h):100)+'%',
        maxHeight:'100%',
        maxWidth:'100%',
        objectFit:'contain',
        transform:`translate(-50%,-50%) rotate(${rotation}deg)`
      }}/>
    {crop && <i style={{left:left+'%',top:top+'%',right:right+'%',bottom:bottom+'%'}}/>}
  </div>
}

function CropControls({shot,patch}:{shot:Shot;patch:(values:Partial<Shot>)=>void}){
  if(!shot.crop)return null
  const crop=shot.crop
  return <div className="crop-tools">
    <small>Only this selection is scanned. The original photo stays intact.</small>
    {['Left','Top','Right','Bottom'].map((side,i)=><label key={side}>{side} {crop[i]}%
      <input type="range" min={0} max={90-crop[(i+2)%4]} value={crop[i]}
        onChange={e=>patch({crop:crop.map((v,j)=>j===i?Number(e.target.value):v)})}/>
    </label>)}
  </div>
}

export default function Intake({initial,parentId}:{initial?:Analysis;parentId?:string}){
  const [request_id]=useState(()=>crypto.randomUUID())
  const [draft,setDraft]=useState(initial)
  const {data:parent,error:parentError}=useData<Analysis>(parentId?'/analyses/'+parentId:'')
  const context=draft?.context||parent?.context
  const {data:guidance}=useData<any>("/india")
  const {data:regions}=useData<string[]>('/regions')
  const {data:capabilities}=useData<{scripts:string[];version:number}>('/capabilities')
  const [consent,setConsent]=useState(false)
  const [cameraPanel,setCameraPanel]=useState<string|null>(null)
  const [shots,setShots]=useState<Shot[]>([])
  const [busy,setBusy]=useState(''),[error,setError]=useState('')
  const [dragSlot,setDragSlot]=useState('')
  const urls=useRef(new Set<string>())
  useEffect(()=>{const active=urls.current;return ()=>active.forEach(url=>URL.revokeObjectURL(url))},[])
  const count=shots.length+(draft?.images.length||0)
  const progressPct=Math.min(100,Math.round((Math.min(count,2)/2)*70 + (Math.max(0,count-2)/4)*30))

  function revoke(url:string){URL.revokeObjectURL(url);urls.current.delete(url)}

  async function validateFile(file:File){
    const validMime=['image/png','image/jpeg'].includes(file.type)
    const validExt=!file.type && /\.(?:png|jpe?g)$/i.test(file.name)
    if(!validMime && !validExt)throw Error('Use a PNG or JPEG image file.')
    if(file.size>10*1024*1024)throw Error('Choose a file no larger than 10 MiB.')
    const url=URL.createObjectURL(file)
    urls.current.add(url)
    const img=new Image()
    img.src=url
    try{await img.decode()}catch{revoke(url);throw Error('This image cannot be read. Try a different photo.')}
    const w=img.naturalWidth,h=img.naturalHeight
    if(w*h>25000000){revoke(url);throw Error('Reduce the photo to 25 megapixels or less.')}
    return {file,url,w,h,rotation:0,crop:null}
  }

  async function add(files:File[], preferredPanel?:string, replaceIndex?:number){
    if(!files.length||busy)return
    setError('')
    const existingForPanel=preferredPanel && replaceIndex===undefined
      ? shots.findIndex(s=>s.panel===preferredPanel)
      : -1
    const targetReplace = replaceIndex!==undefined ? replaceIndex : (files.length===1 && existingForPanel>=0 ? existingForPanel : undefined)
    if(count+files.length-(targetReplace!==undefined?1:0)>6){
      setError('You can attach up to 6 panels for one package.')
      return
    }
    setBusy('Checking photos…')
    try{
      const next=[...shots]
      for(let k=0;k<files.length;k++){
        const item=await validateFile(files[k])
        if(targetReplace!==undefined && k===0){
          const panel=preferredPanel||next[targetReplace].panel
          revoke(next[targetReplace].url)
          next[targetReplace]={...item,panel}
        }else{
          let panel=preferredPanel&&k===0?preferredPanel:''
          if(!panel){
            const used=new Set([...(draft?.images.map(i=>i.panel)||[]),...next.map(s=>s.panel)])
            panel=sides.find(s=>!used.has(s))||'Other'
          }
          next.push({...item,panel})
        }
      }
      setShots(next)
    }catch(e){setError((e as Error).message)}
    finally{setBusy('')}
  }

  async function removeSaved(id:string){
    if(!draft)return
    setBusy('Removing panel…')
    try{
      await api('/analyses/'+draft.id+'/images/'+id,{method:'DELETE'})
      setDraft({...draft,images:draft.images.filter(img=>img.id!==id)})
    }catch(e){setError((e as Error).message)}
    finally{setBusy('')}
  }

  function removeShot(target:Shot){
    setShots(old=>old.filter(s=>s!==target))
    revoke(target.url)
  }

  function patchShot(target:Shot, values:Partial<Shot>){
    setShots(old=>old.map(s=>s===target?{...s,...values}:s))
  }

  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    if(!count||busy)return
    const save=((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement)?.value==='save'
    const form=new FormData(e.currentTarget)
    setBusy('Saving draft…');setError('')
    let current=draft
    try{
      if(!current){
        const {name,...details}=Object.fromEntries(form)
        delete details.screen
        current=await post<Analysis>(parentId?'/analyses/'+parentId+'/rescan':'/analyses',parentId?{request_id}:{request_id,name,context:{...details,jurisdiction:'IN'}})
        if(current.status!=='draft'){go('analysis',current.id);return}
        setDraft(current)
        history.replaceState(null,'','#analysis/'+current.id)
      }
      const endpoint='/analyses/'+current.id
      for(const shot of shots){
        setBusy('Uploading '+shot.file.name+'…')
        const data=new FormData()
        data.set('file',shot.file);data.set('panel',shot.panel);data.set('rotation',String(shot.rotation))
        if(shot.crop){
          const [l,t,r,b]=shot.crop
          data.set('crop',JSON.stringify([l/100,t/100,(100-l-r)/100,(100-t-b)/100]))
        }
        const saved=await post<ImageAsset>(endpoint+'/images',data)
        current={...current,images:[...current.images,saved]}
        setDraft(current);setShots(old=>old.filter(x=>x!==shot));revoke(shot.url)
      }
      if(!save){setBusy('Scanning label…');await post(endpoint+'/submit',{mode:'demo'})}
      if(save)go('workspace')
      else if(initial || location.hash==='#analysis/'+current.id)window.location.reload()
      else go('analysis',current.id)
    }catch(e){
      setError((e as Error).message)
      if(current){
        const saved=await api<Analysis>('/analyses/'+current.id).catch(()=>null)
        if(saved&&saved.status!=='draft'){if(initial || location.hash==='#analysis/'+saved.id)window.location.reload();else go('analysis',saved.id)}
        else if(saved){
          const received=saved.images.length-current.images.length
          if(received>0)setShots(local=>local.slice(received))
          setDraft(saved)
        }
      }
    }finally{setBusy('')}
  }

  if(parentId&&!parent)return <p role="status" className="loading"><LoaderCircle className="spin"/> {parentError||'Opening original scan…'}</p>

  const usedIds=new Set<Shot>()
  const primaryAssignments=primarySlots.map(slot=>{
    const saved=draft?.images.find(img=>img.panel===slot.panel)
    const shot=!saved ? shots.find(s=>s.panel===slot.panel && !usedIds.has(s)) : undefined
    if(shot)usedIds.add(shot)
    return {slot,saved,shot}
  })
  const extraSaved=draft?.images.filter(img=>!primaryAssignments.some(p=>p.saved?.id===img.id))||[]
  const extraShots=shots.filter(s=>!usedIds.has(s))

  return <>
    <form className="stack intake" onSubmit={submit}>
      <a href="#workspace" className="row"><ArrowLeft size={16}/> Workspace</a>
      <div className="page-head">
        <div>
          <h1>{parentId||draft?.parent_id?'Retake / linked rescan':draft?'Resume draft':'Scan a package'}</h1>
          <p className="muted">Add clear photos of one product to extract declarations and inspect evidence.</p>
        </div>
        <span className="badge demo"><FlaskConical/>{DEMO}</span>
      </div>

      {(parentId||draft?.parent_id) && <div className="notice">
        Rescanning <strong>{parentId||draft?.parent_id}</strong>. The original report stays unchanged for comparison.
      </div>}

      <div className="split">
        <fieldset className="card stack" disabled={!!busy}>
          <div className="spread">
            <h2>Package photos</h2>
            <small className="muted"><strong>{count}</strong> of 6 panels</small>
          </div>

          <div className="capture-progress" aria-label="Capture progress">
            <div className="spread">
              <small><strong>{count===0?'Start with Front & Back':count===1?'Add the Back panel for full checks':'Ready to scan — add optional angles if needed'}</strong></small>
              <small className="muted">{Math.min(count,2)}/2 main</small>
            </div>
            <div className="capture-progress-bar" role="progressbar" aria-valuenow={progressPct} aria-valuemin={0} aria-valuemax={100}>
              <div className="capture-progress-fill" style={{width:`${count?progressPct:0}%`}}/>
            </div>
          </div>

          {count<6 && <div className="capture-actions-bar">
            <button type="button" className="btn primary" onClick={()=>setCameraPanel(primaryAssignments.find(p=>!p.saved&&!p.shot)?.slot.panel||'Front')}>
              <Camera size={18}/> Take photo
            </button>
            <label className="btn picker">
              <Upload size={18}/> Upload photos
              <input type="file" multiple accept="image/jpeg,image/png" aria-label="Upload package photos"
                onChange={e=>{void add(Array.from(e.target.files||[]));e.target.value=''}}/>
            </label>
          </div>}

          <div className="slot-grid">
            {primaryAssignments.map(({slot,saved,shot})=>{
              const filled=!!saved||!!shot
              const shotIdx=shot?shots.indexOf(shot):-1
              return <div
                key={slot.panel}
                className={`slot-card${filled?' filled':''}${dragSlot===slot.panel?' drag':''}`}
                onDragOver={e=>{e.preventDefault();setDragSlot(slot.panel)}}
                onDragLeave={()=>setDragSlot('')}
                onDrop={e=>{e.preventDefault();setDragSlot('');void add(Array.from(e.dataTransfer.files),slot.panel)}}
              >
                <div className="slot-head">
                  <span className="slot-title">{slot.label}</span>
                  {filled
                    ? <span className="slot-tag done"><Check size={13}/> Added</span>
                    : <span className="slot-tag">{slot.optional?'Optional':'Recommended'}</span>}
                </div>

                {saved ? <>
                  <div className="slot-thumb-box">
                    <img src={apiUrl('/images/'+saved.id)} alt={`${slot.label} · ${saved.filename}`} style={{width:'100%',height:'100%',objectFit:'contain'}}/>
                  </div>
                  <span className="slot-meta" title={saved.filename}>{saved.filename}</span>
                  <div className="slot-controls">
                    <button type="button" className="btn small" onClick={()=>setCameraPanel(slot.panel)}><Camera/> Retake</button>
                    <button type="button" className="icon-btn" aria-label={`Remove ${saved.filename}`} onClick={()=>removeSaved(saved.id)}><Trash2 size={16}/></button>
                  </div>
                </> : shot ? <>
                  <ShotPreview shot={shot}/>
                  <span className="slot-meta" title={shot.file.name}>{shot.file.name}</span>
                  <div className="slot-controls">
                    <label className="btn small picker">Replace
                      <input type="file" accept="image/png,image/jpeg" aria-label={`Replace ${slot.label} photo`}
                        onChange={e=>{if(e.target.files?.[0])void add([e.target.files[0]],slot.panel,shotIdx);e.target.value=''}}/>
                    </label>
                    <button type="button" className="icon-btn" aria-label={`Rotate ${slot.label}`} title="Rotate 90°"
                      onClick={()=>patchShot(shot,{rotation:(shot.rotation+90)%360,crop:null})}><RotateCw size={15}/></button>
                    <button type="button" className="icon-btn" aria-label={`Crop ${slot.label}`} title={shot.crop?'Clear crop':'Crop'}
                      onClick={()=>patchShot(shot,{crop:shot.crop?null:[5,5,5,5]})}><Crop size={15}/></button>
                    <button type="button" className="icon-btn" aria-label={`Remove ${shot.file.name}`}
                      onClick={()=>removeShot(shot)}><Trash2 size={15}/></button>
                  </div>
                  <CropControls shot={shot} patch={v=>patchShot(shot,v)}/>
                </> : <>
                  <div className="slot-empty">
                    <ImagePlus size={26}/>
                    <span>{slot.hint}</span>
                  </div>
                  <div className="slot-btn-row">
                    <button type="button" className="btn" onClick={()=>setCameraPanel(slot.panel)}>
                      <Camera/> Take
                    </button>
                    <label className="btn picker">
                      <Upload/> Upload
                      <input type="file" accept="image/jpeg,image/png" aria-label={`Upload ${slot.label} photo`}
                        onChange={e=>{if(e.target.files?.[0])void add([e.target.files[0]],slot.panel);e.target.value=''}}/>
                    </label>
                  </div>
                </>}
              </div>
            })}
          </div>

          <div className="tip-strip">
            <Sparkles size={16}/>
            <span>Hold the camera flat in bright, even light to reduce glare and keep MRP and dates legible. JPEG or PNG · up to 10 MiB and 25 MP each.</span>
          </div>

          {extraSaved.map(img=><div className="extra-panel-row" key={img.id}>
            <img className="saved-thumb" src={apiUrl('/images/'+img.id)} alt={img.filename}/>
            <div className="spread">
              <div><strong>{img.panel}</strong><small className="muted" style={{display:'block'}}>{img.filename}</small></div>
              <button type="button" className="icon-btn" aria-label={'Remove '+img.filename} onClick={()=>removeSaved(img.id)}><Trash2 size={16}/></button>
            </div>
          </div>)}

          {extraShots.map(shot=>{
            const idx=shots.indexOf(shot)
            return <div className="extra-panel-row" key={shot.url}>
              <ShotPreview shot={shot}/>
              <div className="stack" style={{gap:8}}>
                <div className="spread">
                  <strong style={{fontSize:13}}>{shot.file.name}</strong>
                  <select aria-label="Panel side" value={shot.panel} style={{width:'auto',minHeight:36,padding:'4px 8px'}}
                    onChange={e=>patchShot(shot,{panel:e.target.value})}>{sides.map(s=><option key={s}>{s}</option>)}</select>
                </div>
                <div className="slot-controls">
                  <label className="btn small picker">Replace
                    <input type="file" accept="image/png,image/jpeg" onChange={e=>{if(e.target.files?.[0])void add([e.target.files[0]],shot.panel,idx);e.target.value=''}}/>
                  </label>
                  <button type="button" className="btn small" onClick={()=>patchShot(shot,{rotation:(shot.rotation+90)%360,crop:null})}><RotateCw/> Rotate</button>
                  <button type="button" className="btn small" onClick={()=>patchShot(shot,{crop:shot.crop?null:[5,5,5,5]})}><Crop/> {shot.crop?'Clear crop':'Crop'}</button>
                  <button type="button" className="icon-btn" aria-label={'Remove '+shot.file.name} onClick={()=>removeShot(shot)}><Trash2 size={15}/></button>
                </div>
              </div>
              <CropControls shot={shot} patch={v=>patchShot(shot,v)}/>
            </div>
          })}

          {count>=3 && count<6 && <label className={'drop-extra picker'+(dragSlot==='Other'?' drag':'')}
            onDragOver={e=>{e.preventDefault();setDragSlot('Other')}}
            onDragLeave={()=>setDragSlot('')}
            onDrop={e=>{e.preventDefault();setDragSlot('');void add(Array.from(e.dataTransfer.files),'Other')}}>
            <span>Add another angle or close-up ({6-count} remaining)</span>
            <span className="btn small"><Upload/> Add photo</span>
            <input type="file" multiple accept="image/jpeg,image/png" aria-label="Add additional panel photos"
              onChange={e=>{void add(Array.from(e.target.files||[]),'Other');e.target.value=''}}/>
          </label>}

          {count>1 && <div className="notice">Make sure every photo is from the same package. Mixing products can create conflicting readings.</div>}
        </fieldset>

        <div className="stack">
          <fieldset className="card stack" disabled={!!busy||!!context}>
            <h2>Product details</h2>
            {guidance && <>
              <a href="#india" style={{fontSize:13}}>India rules · {guidance.preferences.perspective} ↗</a>
              <label>Package type
                <select name="package" defaultValue={context?.package||guidance.preferences.package}>
                  {guidance.packages.map((v:string)=><option key={v}>{v}</option>)}
                </select>
              </label>
              <label>Sales channel
                <select name="online" defaultValue={String(context?.online??guidance.preferences.online)}>
                  <option value="false">Package only</option>
                  <option value="true">Sold online</option>
                </select>
              </label>
            </>}
            <p className="muted" style={{fontSize:12.5}}>{context?'Saved context · read only':'Recorded separately from label evidence.'}</p>
            <label>Product name (optional)
              <input name="name" placeholder="e.g. Sea salt chips" maxLength={120} defaultValue={draft?.name||parent?.name}/>
            </label>
            <div className="inline-fields">
              <label>Category
                <select name="category" defaultValue={context?.category||'Food'}>{CATEGORIES.map(c=><option key={c}>{c}</option>)}</select>
              </label>
              <label>Origin
                <select name="origin" defaultValue={context?.origin||'unknown'}>{ORIGINS.map(o=><option value={o} key={o}>{o[0].toUpperCase()+o.slice(1)}</option>)}</select>
              </label>
            </div>
            <details><summary>Additional context</summary>
              <div className="stack">
                <label>Assessment date · India
                  <input type="date" required name="date" defaultValue={context?.date||new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Kolkata'})}/>
                </label>
                <label>Recorded exception (optional)
                  <input name="exception" maxLength={120} defaultValue={context?.exception}/>
                </label>
                <label>Notes (optional)
                  <textarea name="notes" maxLength={400} defaultValue={context?.notes}/>
                </label>
                <label className="choice">
                  <input type="checkbox" checked={context?!!context.region:consent} onChange={e=>setConsent(e.target.checked)}/>
                  Include my state in regional analytics
                </label>
                {(consent||context?.region) && <label>State or territory
                  <select required name="region" defaultValue={context?.region||''}>
                    <option value="">Choose area</option>
                    {regions?.map(r=><option key={r}>{r}</option>)}
                  </select>
                </label>}
              </div>
            </details>
          </fieldset>

          <fieldset className="card stack" disabled={!!busy}>
            <h2>Screening mode</h2>
            <label className="choice"><input type="radio" defaultChecked name="screen" value="demo" required/> Demonstration {capabilities&&'· v'+capabilities.version}</label>
            <label className="choice muted"><input type="radio" name="screen" disabled/> Reviewed screening (unavailable)</label>
            <small className="muted">No approved legal rule pack is installed. Demo checks are illustrative only.</small>
            {capabilities?.scripts && <small className="muted">OCR · {capabilities.scripts.join(', ')}</small>}
          </fieldset>
        </div>
      </div>

      {error && <p role="alert" className="error">{error}</p>}
      {busy && <div role="status" className="row notice"><LoaderCircle className="spin" size={16}/>{busy}</div>}

      <div className="spread submit-bar">
        <p className="disclaimer">{DISCLAIMER}</p>
        <div className="row">
          <button type="submit" className="btn" value="save" disabled={!count||!!busy}><Save/> Save draft</button>
          <button type="submit" className="btn primary" value="submit" disabled={!count||!!busy}>
            {busy?<LoaderCircle className="spin"/>:<ScanLine/>} Scan label
          </button>
        </div>
      </div>
    </form>

    {cameraPanel && <CameraDialog
      panelLabel={cameraPanel}
      close={()=>setCameraPanel(null)}
      accept={file=>{setCameraPanel(null);void add([file],cameraPanel)}}
      uploadFallback={files=>{void add(files,cameraPanel)}}
    />}
  </>
}
