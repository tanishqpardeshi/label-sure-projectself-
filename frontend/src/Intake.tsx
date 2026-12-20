import {useEffect,useRef,useState} from 'react'
import type {FormEvent} from 'react'
import {ArrowLeft,Camera,Check,Crop,FlaskConical,ImagePlus,LoaderCircle,RotateCw,Save,ScanLine,Trash2,Upload,X} from 'lucide-react'
import {api,CATEGORIES,DEMO,DISCLAIMER,go,ORIGINS,post,type Analysis,type ImageAsset} from './api'
import {useData} from './data'

type Shot={file:File;url:string;panel:string;rotation:number;w:number;h:number;crop:number[]|null}
const sides=['Front','Back','Side','Other']

function CameraDialog({accept,close}:{accept:(photo:File)=>void;close:()=>void}){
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
      try {
        stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'},width:{ideal:2560}},audio:false})
        if(!mounted){stop();return}
        video.current!.srcObject=stream
      }catch{
        setError('Camera unavailable. Allow camera access on HTTPS or localhost, or close this window and choose a file instead.')
      }
    }
    start()
    return ()=>{mounted=false;stop();modal.close()}
  },[])
  useEffect(()=>()=>{if(photo)URL.revokeObjectURL(photo.url)},[photo])
  function capture(){
    const v=video.current!
    const canvas=document.createElement('canvas')
    canvas.width=v.videoWidth;canvas.height=v.videoHeight
    canvas.getContext('2d')?.drawImage(v,0,0)
    canvas.toBlob(blob=>{
      if(!blob){setError('Capture failed. Retake the photo or choose a file instead.');return}
      setPhoto({file:new File([blob],'capture-'+Date.now()+'.jpg',{type:'image/jpeg'}),url:URL.createObjectURL(blob)})
    },'image/jpeg',.96)
  }
  return <dialog ref={dialog} className="camera card" aria-label="Capture package panel" onCancel={close}>
    <div className="stack"><div className="spread"><h2>Capture panel</h2><button type="button" className="icon-btn" onClick={close} aria-label="Close camera"><X/></button></div>
      {error?<p role="alert" className="error">{error}</p>:<>
        <p>Fit one whole panel in the frame. Avoid shadows and glare.</p>
        <video ref={video} autoPlay playsInline muted hidden={!!photo} onCanPlay={()=>setReady(true)}/>
        {photo?<><img src={photo.url} alt="Review captured panel"/><div className="row"><button className="btn" onClick={()=>setPhoto(undefined)}>Retake</button>
          <button className="btn primary" onClick={()=>accept(photo.file)}><Check/> Use photo</button></div></>:
          <button type="button" className="btn primary" disabled={!ready} onClick={capture}><Camera/> Capture</button>}
      </>}
    </div>
  </dialog>
}
function Panel({shot,index,patch,remove,replace}:{shot:Shot;index:number;patch:(values:Partial<Shot>)=>void;remove:()=>void;replace:(file:File)=>void}){
  const {rotation,w,h,crop}=shot
  const swap=rotation%180!==0
  const width=swap?h:w,height=swap?w:h
  const [left,top,right,bottom]=crop||[0,0,0,0]
  return <div className="panel">
    <div className="thumb">
      <div style={{aspectRatio:width+'/'+height,width:Math.min(245,185*width/height),maxWidth:'100%'}}>
        <img alt={shot.file.name} src={shot.url} style={{width:w/width*100+'%',height:h/height*100+'%',transform:'translate(-50%,-50%) rotate('+rotation+'deg)'}}/>
        {crop&&<i style={{left:left+'%',top:top+'%',right:right+'%',bottom:bottom+'%'}}/>}
      </div>
    </div>
    <div className="stack">
      <strong>{shot.file.name}</strong>
      <select aria-label={'Panel '+(index+1)} value={shot.panel} onChange={e=>patch({panel:e.target.value})}>{sides.map(side=><option key={side}>{side}</option>)}</select>
      <div className="row">
        <button type="button" className="btn small" onClick={()=>patch({rotation:(rotation+90)%360,crop:null})}><RotateCw/> Rotate</button>
        <button type="button" className="btn small" onClick={()=>patch({crop:crop?null:[5,5,5,5]})}><Crop/> {crop?'Clear crop':'Crop'}</button>
        <label className="btn small picker">Replace<input type="file" accept="image/png,image/jpeg" onChange={e=>{if(e.target.files?.[0])replace(e.target.files[0]);e.target.value=''}}/></label>
        <button type="button" className="icon-btn" aria-label={'Remove '+shot.file.name} onClick={remove}><Trash2/></button>
      </div>
    </div>
    {crop&&<div className="crop-tools">
      <small>Only this selection will be read. The original is kept. Rotation clears the crop.</small>
      {['Left','Top','Right','Bottom'].map((side,i)=><label key={side}>{side} {crop[i]}%<input type="range" min={0} max={90-crop[(i+2)%4]} value={crop[i]} onChange={e=>patch({crop:crop.map((v,j)=>j===i?Number(e.target.value):v)})}/></label>)}
    </div>}
  </div>
}
export default function Intake({initial,parentId}:{initial?:Analysis;parentId?:string}){
  const [draft,setDraft]=useState(initial)
  const {data:parent,error:parentError}=useData<Analysis>(parentId?'/analyses/'+parentId:'')
  const context=draft?.context||parent?.context
  const {data:guidance}=useData<any>("/india")
  const {data:regions}=useData<string[]>('/regions')
  const {data:capabilities}=useData<{scripts:string[];version:number}>('/capabilities')
  const [consent,setConsent]=useState(false),[camera,setCamera]=useState(false)
  const [shots,setShots]=useState<Shot[]>([])
  const [busy,setBusy]=useState(''),[error,setError]=useState('')
  const urls=useRef(new Set<string>())
  useEffect(()=>{const active=urls.current;return ()=>active.forEach(url=>URL.revokeObjectURL(url))},[])
  const count=shots.length+(draft?.images.length||0)
  const [drag,setDrag]=useState(false)
  function revoke(url:string){URL.revokeObjectURL(url);urls.current.delete(url)}
  async function add(files:File[],index?:number){
    if(!files.length||busy)return
    setError('')
    if(count+files.length-(index!==undefined?1:0)>6){setError('Choose up to six panels for one product.');return}
    setBusy('Checking images…')
    try{
      const next=[...shots]
      for(const file of files){
        if(!['image/png','image/jpeg'].includes(file.type))throw Error('Use a PNG or JPEG file.')
        if(file.size>10*1024*1024)throw Error('Choose a file no larger than 10 MiB.')
        const url=URL.createObjectURL(file)
        urls.current.add(url)
        const img=new Image()
        img.src=url
        try{await img.decode()}catch{revoke(url);throw Error('This file cannot be read. Try a different photo.')}
        const w=img.naturalWidth,h=img.naturalHeight
        if(w*h>25000000){revoke(url);throw Error('Reduce the photo to 25 megapixels or less.')}
        const panel=index===undefined?sides[Math.min(3,next.length+(draft?.images.length||0))]:next[index].panel
        const item={file,url,panel,w,h,rotation:0,crop:null}
        if(index===undefined)next.push(item)
        else {revoke(next[index].url);next[index]=item}
      }
      setShots(next)
    }catch(e){setError((e as Error).message)}
    finally{setBusy('')}
  }
  async function remove(id:string){
    if(!draft)return
    setBusy('Removing panel…')
    try{
      await api('/analyses/'+draft.id+'/images/'+id,{method:'DELETE'})
      setDraft({...draft,images:draft.images.filter(img=>img.id!==id)})
    }catch(e){setError((e as Error).message)}
    finally{setBusy('')}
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
        current=await post<Analysis>(parentId?'/analyses/'+parentId+'/rescan':'/analyses',parentId?{}:{name,context:{...details,jurisdiction:'IN'}})
        setDraft(current)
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
      if(!save){setBusy('Submitting…');await post(endpoint+'/submit',{mode:'demo'})}
      if(save)go('workspace')
      else if(initial)window.location.reload()
      else go('analysis',current.id)
    }catch(e){
      setError((e as Error).message)
      if(current){
        // Reconcile with persisted state if the response was lost during upload or submission.
        const saved=await api<Analysis>('/analyses/'+current.id).catch(()=>null)
        if(saved&&saved.status!=='draft'){if(initial)window.location.reload();else go('analysis',saved.id)}
        else if(saved){
          const received=saved.images.length-current.images.length
          if(received>0)setShots(local=>local.slice(received))
          setDraft(saved)
        }
      }
    }finally{setBusy('')}
  }
  if(parentId&&!parent)return <p role="status">{parentError||'Opening original analysis…'}</p>
  return <>
    <form className="stack intake" onSubmit={submit}>
      <a href="#workspace" className="row"><ArrowLeft size={16}/> Workspace</a>
      <div className="page-head"><h1>{parentId||draft?.parent_id?'Linked rescan':draft?'Resume draft':'New analysis'}</h1><span className="badge"><FlaskConical/>{DEMO}</span></div>
      {(parentId||draft?.parent_id)&&<div className="notice">Rescanning {parentId||draft?.parent_id}. The original report will stay unchanged.</div>}
      <div className="split">
        <fieldset className="card stack" disabled={!!busy}>
          <div className="spread"><h2>Package photos</h2><small className="muted">{count} / 6 panels</small></div>
          <p className="muted">Use one product only. Include front and back. Avoid glare and cut-off text. Photograph curved packs from several angles.</p>
          {draft?.images.map(img=><div className="spread" key={img.id}>
            <img className="saved-thumb" src={'/api/images/'+img.id} alt={img.filename}/>{img.panel} · {img.filename}
            <button type="button" className="icon-btn" aria-label={'Remove '+img.filename} onClick={()=>remove(img.id)}><Trash2/></button>
          </div>)}
          {shots.map((shot,i)=><Panel key={shot.url} shot={shot} index={i}
            patch={values=>setShots(shots.map((s,j)=>j===i?{...s,...values}:s))}
            replace={file=>add([file],i)}
            remove={()=>{setShots(shots.filter(s=>s!==shot));revoke(shot.url)}}/>)}
          {count<6&&<>
            <label className={'drop picker '+(drag?'drag':'')} onDragOver={e=>{e.preventDefault();setDrag(true)}} onDragLeave={()=>setDrag(false)} onDrop={e=>{e.preventDefault();setDrag(false);add(Array.from(e.dataTransfer.files))}}>
              <ImagePlus size={34}/><strong>Drop photos here</strong>
              <span>JPEG or PNG · 10 MiB and 25 MP each</span>
              <span className="btn small"><Upload/> Choose files</span>
              <input type="file" multiple accept="image/jpeg,image/png" aria-label="Choose panel photos" onChange={e=>{add(Array.from(e.target.files||[]));e.target.value=''}}/>
            </label>
            <button type="button" className="btn" onClick={()=>setCamera(true)}><Camera/> Use camera</button>
          </>}
          {count>1&&<div className="notice">Check that every panel is from the same package. Mixing products may create conflicting readings.</div>}
        </fieldset>
        <div className="stack">
          <fieldset className="card stack" disabled={!!busy||!!context}>
            <h2>Product details</h2>
            {guidance&&<><a href="#india">India rules · {guidance.preferences.perspective} ↗</a><label>Package type<select name="package" defaultValue={context?.package||guidance.preferences.package}>{guidance.packages.map((v:string)=><option key={v}>{v}</option>)}</select></label><label>Sales channel<select name="online" defaultValue={String(context?.online??guidance.preferences.online)}><option value="false">Package only</option><option value="true">Sold online</option></select></label></>}
            <p className="muted">{context?'Saved context · read only':'Your inputs are recorded separately from OCR evidence.'}</p>
            <label>Product name (optional)<input name="name" placeholder="e.g. Sea salt chips" maxLength={120} defaultValue={draft?.name||parent?.name}/></label>
            <div className="inline-fields">
              <label>Category<select name="category" defaultValue={context?.category||'Food'}>{CATEGORIES.map(c=><option key={c}>{c}</option>)}</select></label>
              <label>Origin<select name="origin" defaultValue={context?.origin||'unknown'}>{ORIGINS.map(o=><option value={o} key={o}>{o[0].toUpperCase()+o.slice(1)}</option>)}</select></label>
            </div>
            <details><summary>Additional context</summary>
              <div className="stack">
                <label>Assessment date · India<input type="date" required name="date" defaultValue={context?.date||new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Kolkata'})}/></label>
                <label>Recorded exception (optional)<input name="exception" maxLength={120} defaultValue={context?.exception}/></label>
                <label>Notes (optional)<textarea name="notes" maxLength={400} defaultValue={context?.notes}/></label>
                <label className="choice"><input type="checkbox" checked={context?!!context.region:consent} onChange={e=>setConsent(e.target.checked)}/> Include my state in regional analytics</label>
                {(consent||context?.region)&&<label>State or territory<select required name="region" defaultValue={context?.region||''}><option value="">Choose area</option>{regions?.map(r=><option key={r}>{r}</option>)}</select></label>}
              </div>
            </details>
          </fieldset>
          <fieldset className="card stack" disabled={!!busy}>
            <h2>Screening mode</h2>
            <label className="choice"><input type="radio" defaultChecked name="screen" value="demo" required/> Demonstration {capabilities&&'· v'+capabilities.version}</label>
            <label className="choice muted"><input type="radio" name="screen" disabled/> Reviewed screening</label>
            <small className="muted">No approved rule pack is available. Demo checks are illustrative only.</small>
            {capabilities?.scripts&&<small className="muted">OCR · {capabilities.scripts.join(', ')}</small>}
          </fieldset>
        </div>
      </div>
      {error&&<p role="alert" className="error">{error}</p>}
      <div role="status">{busy}</div>
      <div className="spread submit-bar"><p className="disclaimer">{DISCLAIMER}</p>
        <div className="row">
          <button type="submit" className="btn" value="save" disabled={!count||!!busy}><Save/> Save draft</button>
          <button type="submit" className="btn primary" value="submit" disabled={!count||!!busy}>{busy?<LoaderCircle className="spin"/>:<ScanLine/>} Start analysis</button>
        </div>
      </div>
    </form>
    {camera&&<CameraDialog close={()=>setCamera(false)} accept={file=>{setCamera(false);add([file])}}/>}
  </>
}
