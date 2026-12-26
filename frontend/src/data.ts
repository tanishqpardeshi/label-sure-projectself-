import {useEffect,useState} from 'react'
import {api} from './api'

export function useData<T>(path:string,interval=0,timeout=0) {
  const [result,setResult]=useState<{path:string;data?:T;error?:string}>({path})
  const [nonce,setNonce]=useState(0)
  useEffect(()=>{
    if(!path)return
    const controller=new AbortController()
    let timer:number
    async function read(){
      try{
        const signal=timeout?AbortSignal.any([controller.signal,AbortSignal.timeout(timeout)]):controller.signal
        const data=await api<T>(path,{signal})
        if(!controller.signal.aborted)setResult({path,data})
      }catch(e){
        if(!controller.signal.aborted)setResult(r=>({path,data:path===r.path?r.data:undefined,error:(e as Error).name==='TimeoutError'?'Request timed out. Please retry.':(e as Error).message}))
      }
      if(interval&&!controller.signal.aborted)timer=window.setTimeout(read,interval)
    }
    read()
    return ()=>{controller.abort();clearTimeout(timer)}
  },[path,interval,nonce,timeout])
  return {...(path===result.path ? result : {}),loading:path!==result.path||!('data' in result||result.error),
    refresh:()=>{if(timeout)setResult({path});setNonce(v=>v+1)}}
}
export const formatDate=(stamp:string)=>new Date(stamp).toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'})
