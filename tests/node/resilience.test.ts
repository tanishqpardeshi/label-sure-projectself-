import assert from 'node:assert/strict'
import test from 'node:test'
import {demoPack,evaluate,validatePack} from '../../server/engine.ts'
import {runPipeline} from '../../server/pipeline.ts'
import {db,type AnalysisRow} from '../../server/store.ts'
import {remoteCheckpoint} from '../../server/remote.ts'

test('one rule fault logs only a reference and does not suppress other checks',t=>{
  const log=t.mock.method(console,'error',()=>{})
  const pack=demoPack()
  Object.defineProperty(pack.rules[0],'category',{get(){throw Error('sensitive input')}})
  const result=evaluate(pack,[],{date:'2026-01-01'},[])
  assert.equal(result.checks.length,pack.rules.length)
  assert.equal(result.checks[0].outcome,'Unverified')
  const ref=log.mock.calls[0].arguments[1]
  assert.match(ref,/^[a-f0-9]{12}$/)
  assert.ok(result.checks[0].reason.includes(ref))
  assert.ok(!JSON.stringify(log.mock.calls[0].arguments).includes('sensitive input'))
  assert.equal(validatePack({...demoPack(),rules:[]}).valid,false)
  assert.equal(validatePack({...demoPack(),rules:[{operator:'constructor'}]}).valid,false)
})

test('failed extraction keeps raw OCR, never emits a completed result or exception details',async t=>{
  t.mock.method(console,'error',()=>{})
  const row={status:'draft'} as AnalysisRow
  await runPipeline(row,async()=>{assert.equal(row.status,'queued')},async()=>{
    assert.equal(row.status,'processing')
    row.raw_ocr=['raw line']
    throw Error('private exception')
  })
  assert.equal(row.status,'failed')
  assert.equal(row.snapshot,null)
  assert.deepEqual(row.raw_ocr,['raw line'])
  assert.doesNotMatch(row.error,/private/)
  await runPipeline(row,async()=>{},async()=>{})
  assert.equal(row.status,'failed')
})

test('cleanup preserves shared bytes, rejects unconfirmed deletion and resumes after restart',async()=>{
  let row:Buffer|undefined
  const sql={load:async()=>row,save:async(data:Buffer)=>{row=data}}
  const files=new Map<string,Buffer>()
  let offline=true
  const objects={
    put:async(key:string,bytes:Buffer)=>{files.set(key,bytes)},
    get:async(key:string)=>files.get(key)!,
    remove:async(key:string)=>{if(offline)throw Error('offline');files.delete(key)}
  }
  const store=remoteCheckpoint(sql,objects)
  const bytes=Buffer.from('shared')
  const snapshot={format:1,data:{...db,blobs:new Map([['one',bytes],['two',bytes]])}}
  await store.write(snapshot)
  snapshot.data.blobs.delete('one')
  await store.write(snapshot)
  assert.equal(files.size,1)
  snapshot.data.blobs.clear()
  await assert.rejects(store.write(snapshot),/offline/)
  const resumed=remoteCheckpoint(sql,objects)
  assert.equal((await resumed.read()).data.blobs.size,0)
  assert.equal(resumed.pendingCleanup(),1)
  offline=false
  await resumed.write(snapshot,true)
  assert.equal(files.size,0)
  assert.equal(resumed.pendingCleanup(),0)
})
