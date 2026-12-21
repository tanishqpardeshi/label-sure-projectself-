import {now,uid,type AnalysisRow} from './store.ts'

export function transition(a: AnalysisRow,status:'queued'|'processing'|'completed'|'failed',stage:string) {
  if (status==='completed' && !a.snapshot) throw Error('Missing report')
  a.updated_at=now()
  a.status=status
  a.stage=stage
  a.transitions ??= []
  a.transitions.push({status,at:a.updated_at})
}

export function failRun(a: AnalysisRow,stage:string,message:string) {
  transition(a,'failed',stage)
  a.error=message
  a.snapshot=null
  a.outcome='Unverified'
  a.needs_review=true
}

export async function runPipeline(a:AnalysisRow,save:()=>Promise<void>,process:()=>Promise<void>) {
  if (a.status!=='draft' && a.status!=='failed') return
  a.attempts=(a.attempts??0)+1
  a.error=''
  a.outcome=''
  transition(a,'queued','Waiting for processing')
  try {
    await save()
    if ((a.status as string)==='cancelled') return
    transition(a,'processing','Checking rule availability')
    await process()
    if (a.snapshot && !a.error && a.outcome && a.version!==null) {
      transition(a,'completed','Report ready')
      delete a.raw_ocr
    } else if ((a.status as string)!=='failed') throw Error('Incomplete processing')
  } catch {
    const ref=uid().slice(0,12)
    console.error('Analysis processing failed',ref)
    failRun(a,'Processing failed','Unable to finish this scan. Retry or contact support with reference '+ref+'.')
  }
}
