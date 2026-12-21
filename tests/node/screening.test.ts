import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import test from 'node:test'
import {demoPack,evaluate,validatePack} from '../../server/engine.ts'
import {guide} from '../../server/catalog.ts'
import {prepareImage,recognizeImage} from '../../server/ocr.ts'
import {extractFields,type OcrResult} from '../../server/vision.ts'

const context={date:'2026-01-01',category:'Food',jurisdiction:'IN',origin:'domestic'}
function fixture(text:string[],confidence:number|null=1) {
  const panel:OcrResult={engine:'unit',codes:[],lines:text.map((line,i)=>({
    text:line,confidence,id:String(i),image_id:'panel',box:[0,0.1*i,0.8,0.08],
  }))}
  const fields=extractFields([panel])
  return {fields,panel,report:evaluate(demoPack(),fields,context,panel.lines)}
}

test('real OCR exact matches per field against independent sample labels',async t=>{
  const labels:Record<string,Record<string,[string,string]>>=JSON.parse(readFileSync('samples/ground_truth.json','utf8'))
  const scores:Record<string,[number,number]>={}
  const errors:string[]=[]
  for(const [name,expected] of Object.entries(labels)){
    const image=prepareImage(readFileSync('samples/'+name),name,0,null)
    const fields=extractFields([await recognizeImage(image.display,name,image.metadata)])
    if(!Object.keys(expected).length) assert.equal(fields.length,0)
    for(const [key,[value,unit]] of Object.entries(expected)){
      const candidates=fields.filter(f=>f.key===key)
      const [f]=candidates
      const score=scores[key]??=[0,0]
      score[1]++
      if(candidates.length===1 && f.value===value && f.unit===unit && !f.issue) score[0]++
      else errors.push(name+'/'+key)
    }
  }
  const [matches,total]=Object.values(scores).reduce(([m,n],[a,b])=>[m+a,n+b],[0,0])
  t.diagnostic(JSON.stringify({matches,total,scores,errors}))
  assert.ok(total>0 && matches/total>=0.9)
})

test('no inferred values in missing, ambiguous date, misplaced licence or unknown unit cases',t=>{
  const cases:[string,string,string][]=[
    ['Batch: A12','mrp','DEMO-MRP'],['MRP:','mrp','DEMO-MRP'],
    ['Mfg: 03/04/2026','manufacture_date','DEMO-DATE'],
    ['Use by: 11/12/2026','use_by','DEMO-DATE'],
    ['Net Quantity: 4 scoops','net_quantity','DEMO-QTY'],
    ['Net Quantity: 20','net_quantity','DEMO-QTY'],
    ['FSSAI licence no. 12345678901234','net_quantity','DEMO-QTY'],
    ['MRP: FSSAI licence no. 12345678901234','mrp','DEMO-MRP'],
  ]
  let guesses=0
  for(const [text,key,id] of cases){
    const {fields,report}=fixture([text])
    if(fields.some(f=>f.key===key && f.value)) guesses++
    assert.equal(report.checks.find(c=>c.id===id)?.outcome,'Unverified',text)
  }
  t.diagnostic(guesses+'/'+cases.length+' guessed values')
  assert.equal(guesses,0)
  const misplaced=fixture(['FSSAI licence no. 12345678901234'])
  assert.deepEqual(misplaced.fields.map(f=>f.key),['fssai'])
  assert.equal(guide(context,misplaced.fields).find(r=>r.id==='FS-06')?.status,'Evidence linked')
  assert.ok(misplaced.report.checks.every(c=>c.outcome==='Unverified'))
})

test('all registered operator fixtures repeat exactly and adverse results trace to source',t=>{
  const pack=demoPack()
  const result=validatePack(pack)
  assert.deepEqual(result,validatePack(pack))
  assert.ok(result.valid && result.fixtures.every(f=>f.passed))
  assert.equal(result.fixtures.length,pack.rules.reduce((n,r)=>n+r.tests.length,0))
  t.diagnostic(result.fixtures.length+' deterministic fixtures')
  const lines=['Net Quantity: 0 g','MRP: INR 0','Mfg: 2026-04-01','Use by: 2026-01-01']
  const {fields,panel,report}=fixture(lines)
  assert.deepEqual(report.counts,{Pass:0,Fail:2,Warning:1,Unverified:0})
  assert.deepEqual(report,evaluate(pack,fields,context,panel.lines))
  for(const c of report.checks){
    assert.ok(pack.rules.some(r=>r.id===c.id))
    assert.ok(c.region_ids.length && c.region_ids.every(id=>panel.lines.some(r=>r.id===id && r.image_id==='panel' && r.box[2]>0 && r.box[3]>0)))
  }
  for(const confidence of [null,0.849]) assert.equal(fixture(lines,confidence).report.counts.Unverified,3)
  assert.equal(evaluate(pack,fields,context,[]).counts.Unverified,3)
  pack.rules[0].category='Electronics'
  pack.rules[1].origin='imported'
  pack.rules[2].effective_from='2027-01-01'
  const excluded=evaluate(pack,fields,context,panel.lines)
  assert.equal(excluded.checks.length,0)
  assert.deepEqual(excluded.exclusions.map(e=>e.id),pack.rules.map(r=>r.id))
  assert.notEqual(excluded.outcome,'Pass')
})
