import {randomBytes} from 'node:crypto'
import {deserialize,serialize} from 'node:v8'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { spawn, spawnSync, type ChildProcess } from 'node:child_process'
import { once } from 'node:events'
import net from 'node:net'
import test from 'node:test'

// Exercise the actual Node server with secure login, private data and real OCR.
test('Node HTTP upload, permissions, complaint transitions and restart persistence', { timeout: 120000 }, async () => {
  fs.mkdirSync('.local', { recursive: true })
  const directory = fs.mkdtempSync(path.resolve('.local/node-http-'))
  const env = { ...process.env, LABELSURE_NODE_DATA: directory, ENABLE_DEMO_ACCOUNTS: 'false', LABELSURE_DEMO: '1', LABELSURE_STORAGE: 'local', NODE_ENV: 'test' }
  const password = randomBytes(24).toString('hex')
  for (const [email, role] of [['maker@test.invalid', 'manufacturer'], ['other@test.invalid', 'manufacturer'], ['consumer@test.invalid', 'consumer'], ['other-consumer@test.invalid', 'consumer'], ['supervisor@test.invalid', 'inspector'], ['officer@test.invalid', 'inspector'], ['admin@test.invalid', 'maintainer'], ['reviewer@test.invalid', 'maintainer']]) {
    const provision = spawnSync(process.execPath, ['scripts/node-account.ts'], { env, input: JSON.stringify({ email, role, password }), encoding: 'utf8' })
    assert.equal(provision.status, 0, provision.stderr)
  }
  const listener = net.createServer()
  await new Promise<void>(resolve => listener.listen(0, '127.0.0.1', resolve))
  const port = (listener.address() as net.AddressInfo).port
  await new Promise<void>(resolve => listener.close(() => resolve()))
  const base = `http://127.0.0.1:${port}`
  let server: ChildProcess | undefined
  let logs = ''
  async function start(extra: Record<string, string> = {}, cwd=process.cwd()) {
    server = spawn(process.execPath, [path.resolve('server.ts')], { cwd, env: { ...env, PORT: String(port), ...extra }, stdio: ['ignore', 'pipe', 'pipe'] })
    server.stdout!.on('data', chunk => { logs += chunk })
    server.stderr!.on('data', chunk => { logs += chunk })
    for (let n = 0; n < 100; n++) {
      try { if ((await fetch(`${base}/health`)).ok) return } catch { /* starting */ }
      if (server.exitCode !== null) throw new Error(logs)
      await new Promise(resolve => setTimeout(resolve, 50))
    }
    throw new Error(`Server did not start: ${logs}`)
  }
  async function stop() {
    if (server && server.exitCode === null && server.signalCode === null) {
      const stopped = once(server, 'exit')
      server.kill('SIGTERM')
      await stopped
    }
  }
  async function request(url: string, cookie = '', body?: unknown, method?: string) {
    return fetch(base + url, {
      method: method || (body === undefined ? 'GET' : 'POST'),
      headers: { 'X-LabelSure': '1', Cookie: cookie, ...(body && !(body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}) },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    })
  }
  async function login(email: string) {
    const response = await request('/api/login', '', { email, password })
    assert.equal(response.status, 200)
    const user = await response.json()
    assert.equal(user.password_hash, undefined)
    return response.headers.get('set-cookie')!.split(';')[0]
  }
  try {
    await start({ COMPLAINT_ROUTES: JSON.stringify({ '*': 'officer@test.invalid' }), COMPLAINT_ESCALATIONS: JSON.stringify({ '*': 'supervisor@test.invalid' }) })
    assert.equal((await request('/api/demo', '', { role: 'maintainer' })).status, 404)
    for (const email of ['maker@test.invalid', 'absent@test.invalid']) {
      const failure = await request('/api/login', '', { email, password: 'wrong' })
      assert.equal(failure.status, 401)
      assert.equal((await failure.json()).detail, 'Email or password is incorrect.')
    }
    const maker = await login('maker@test.invalid')
    const other = await login('other@test.invalid')
    const consumer = await login('consumer@test.invalid')
    const otherConsumer = await login('other-consumer@test.invalid')
    const officer = await login('officer@test.invalid')
    const admin = await login('admin@test.invalid')
    assert.equal((await request('/api/me', maker, { role: 'maintainer', name: 'Maker' }, 'PATCH').then(r => r.json())).role, 'manufacturer')
    assert.equal((await request('/api/readiness', maker)).status, 403)
    for (const perspective of ['MSME', 'Legal Metrology Inspector', 'Administrator']) {
      assert.equal((await request('/api/india', maker, { perspective }, 'PUT')).status, 200)
      assert.equal((await request('/api/me', maker).then(r => r.json())).role, 'manufacturer')
      assert.equal((await request('/api/readiness', maker)).status, 403)
    }
    assert.equal((await request('/api/analyses')).status, 401)

    const intake = { name: 'Real blank upload', context: { mode: 'demo' }, request_id:'resume-test' }
    const draft = await request('/api/analyses', maker, intake).then(r => r.json())
    assert.equal((await request('/api/analyses',maker,intake).then(r=>r.json())).id,draft.id)
    assert.equal((await request('/api/analyses/'+draft.id+'/submit',maker,{})).status,422)
    const huge=spawnSync('.venv/bin/python',['-c','import sys; from PIL import Image; Image.new("1",(5001,5000)).save(sys.stdout.buffer,"PNG")'])
    assert.equal(huge.status,0)
    for (const bytes of [huge.stdout,Buffer.alloc(0),Buffer.from('unsupported'),Buffer.from('89504e470d0a1a0a','hex'),Buffer.alloc(10485762)]) {
      const invalid=new FormData()
      invalid.append('file',new Blob([bytes]),'front.png')
      assert.equal((await request('/api/analyses/'+draft.id+'/images',maker,invalid)).status,422)
    }
    assert.deepEqual((await request('/api/analyses/'+draft.id,maker).then(r=>r.json())).images,[])
    const image = new FormData()
    image.append('file', new Blob([fs.readFileSync('samples/blank.png')]), 'front.png')
    image.append('request_id','upload-1')
    const upload = await request(`/api/analyses/${draft.id}/images`, maker, image)
    assert.equal(upload.status, 200, await upload.clone().text())
    const uploaded = await upload.json()
    assert.equal((await request('/api/analyses/'+draft.id+'/images',maker,image).then(r=>r.json())).id,uploaded.id)
    const submit = await request(`/api/analyses/${draft.id}/submit`, maker, {})
    assert.equal(submit.status, 200)
    const blank = await submit.json()
    assert.equal(blank.status,'failed')
    assert.equal(blank.snapshot,null)
    assert.equal(blank.outcome,'Unverified')
    assert.match(blank.stage,/No readable text/)
    assert.deepEqual(blank.transitions.map((t:{status:string})=>t.status),['queued','processing','failed'])
    assert.equal((await request('/api/analyses/'+draft.id+'/report.json',maker)).status,409)
    for (const cookie of [other, admin, consumer]) {
      assert.equal((await request(`/api/analyses/${draft.id}`, cookie)).status, 404)
      assert.equal((await request(`/api/images/${uploaded.id}`, cookie)).status, 404)
      assert.equal((await request(`/api/analyses/${draft.id}/report.pdf`, cookie)).status, 404)
    }
    const reviewer = await login('reviewer@test.invalid')
    const notes = '/api/india/notes'
    const rule = (await request('/api/india', maker).then(r => r.json())).rules.find((r: {status:string}) => r.status !== 'Excluded').id
    const today = new Date().toISOString().slice(0, 10)
    const draftNote = { rule, start: today, end: today, text: 'Synthetic review example', citation: 'Test citation' }
    assert.equal((await request(notes, maker, draftNote)).status, 403)
    for (const change of [{ start: '2025-02-29' }, { end: '2000-01-01' }, { rule: 'missing' }])
      assert.equal((await request(notes, admin, { ...draftNote, ...change })).status, 422)
    for (const [index, change] of [{}, { region: 'Kerala' }, { start: '2099-01-01', end: null }, {}].entries()) {
      const response = await request(notes, admin, { ...draftNote, ...change })
      assert.equal(response.status, 201)
      const note = (await response.json()).history[0]
      assert.equal(note.version, index + 1)
      const url = notes + '/' + note.id + '/review'
      const decision = { state: index === 3 ? 'rejected' : 'accepted', reason: 'Test decision' }
      assert.equal((await request(url, admin, decision)).status, 403)
      assert.equal((await request(url, maker, decision)).status, 403)
      assert.equal((await request(url, reviewer, decision)).status, 200)
      assert.equal((await request(url, reviewer, decision)).status, 409)
    }
    assert.deepEqual((await request('/api/analyses/'+draft.id, maker).then(r=>r.json())).context.reference_notes, [])
    const sample = await request('/api/sample', maker, {}).then(r => r.json())
    assert.equal(sample.status, 'completed')
    const sampleReport = await request(`/api/analyses/${sample.id}/report.json`, maker).then(r => r.json())
    assert.deepEqual(sampleReport.context.reference_notes.map((n:{version:number})=>n.version), [1])
    assert.equal(sampleReport.mode, 'demo')
    const persisted=deserialize(fs.readFileSync(path.join(directory,'state.bin'))).data.analyses.get(sample.id)
    assert.deepEqual(sampleReport,JSON.parse(JSON.stringify(persisted.snapshot)))
    assert.equal(sampleReport.rule_set_version,persisted.version)
    assert.equal(persisted.version,1)
    assert.ok(sampleReport.regions.some((line: { text: string }) => /120\s*g/.test(line.text)))
    let target = sampleReport.context.reference_notes[0].id
    for (const action of ['replace', 'withdraw']) {
      const amendment = { ...draftNote, end: null, target, action }
      const result = await request(notes, admin, amendment).then(r => r.json())
      const change = result.history[0]
      assert.equal(change.state, 'pending')
      const decision = { state: 'accepted', reason: 'Checked amendment' }
      assert.equal((await request(notes + '/' + change.id + '/review', reviewer, decision)).status, 200)
      assert.equal((await request(notes, admin, amendment)).status, 409)
      const scan = await request('/api/sample', maker, {}).then(r => r.json())
      assert.deepEqual(scan.context.reference_notes.map((n:{id:string}) => n.id), action === 'replace' ? [change.id] : [])
      target = change.id
    }
    const pdf = await request(`/api/analyses/${sample.id}/report.pdf`, maker)
    assert.equal(pdf.status, 200)
    const pdfBytes = Buffer.from(await pdf.arrayBuffer())
    assert.match(pdfBytes.subarray(0, 5).toString(), /%PDF-/)
    function inspectPdf(pdfBytes:Buffer){
      const inspected = spawnSync('.venv/bin/python', ['-c', 'import sys,io,json; from pypdf import PdfReader; r=PdfReader(io.BytesIO(sys.stdin.buffer.read())); print(json.dumps({"text":"\\n".join(p.extract_text() for p in r.pages),"images":sum(len(p.images) for p in r.pages)}))'], { input: pdfBytes, encoding: 'utf8' })
      assert.equal(inspected.status, 0, inspected.stderr)
      return JSON.parse(inspected.stdout)
    }
    const contents=inspectPdf(pdfBytes)
    for (const value of [sample.id, sampleReport.completed_at, 'DEMO v' + sampleReport.version,
      sampleReport.outcome, 'Test citation', sampleReport.disclaimer]) {
      assert.ok(contents.text.replace(/\s+/g,' ').includes(value), value)
    }
    assert.ok(contents.text.includes('120 g'))
    assert.ok(contents.text.includes('India reference checklist'))
    assert.ok(contents.images > 0)
    for(const check of sampleReport.checks) {
      assert.ok(contents.text.includes(check.id))
      assert.ok(contents.text.includes(check.outcome+' '+check.title))
      for (const field of check.inputs) if(field.value) assert.ok(contents.text.includes(field.value))
    }
    if(process.env.LABELSURE_TEST_PDF_DIR)
      fs.writeFileSync(path.join(process.env.LABELSURE_TEST_PDF_DIR,'report.pdf'),pdfBytes,{mode:0o600})

    const adverse=await request('/api/analyses',maker,{name:'Evidence links'}).then(r=>r.json())
    const adversePath='/api/analyses/'+adverse.id
    for(const name of ['zero.png','warning.png']){
      const data=new FormData()
      data.append('file',new Blob([fs.readFileSync('samples/'+name)]),name)
      assert.equal((await request(adversePath+'/images',maker,data)).status,200)
    }
    await request(adversePath+'/submit',maker,{})
    const json=await request(adversePath+'/report.json',maker).then(r=>r.json())
    const saved=deserialize(fs.readFileSync(path.join(directory,'state.bin'))).data.analyses.get(adverse.id)
    assert.deepEqual(json,JSON.parse(JSON.stringify(saved.snapshot)))
    assert.equal(json.counts.Fail,1)
    assert.equal(json.counts.Warning,1)
    const adversePdf=await request(adversePath+'/report.pdf',maker)
    assert.equal(adversePdf.status,200)
    const bytes=Buffer.from(await adversePdf.arrayBuffer())
    if(process.env.LABELSURE_TEST_PDF_DIR)
      fs.writeFileSync(path.join(process.env.LABELSURE_TEST_PDF_DIR,'adverse.pdf'),bytes,{mode:0o600})
    const text=inspectPdf(bytes).text.replace(/\s+/g,' ')
    for(const item of [saved.id,'DEMO v'+saved.version,json.disclaimer,'OVERALL RESULT '+saved.outcome])
      assert.ok(text.includes(item))
    for(const check of json.checks){
      assert.ok(text.includes(check.outcome+' '+check.title))
      assert.ok(text.includes(check.id))
      if(!['Warning','Fail'].includes(check.outcome)) continue
      assert.ok(check.region_ids.length)
      for(const id of check.region_ids){
        const region=json.regions.find((r:{id:string})=>r.id===id)
        assert.ok(region.box[2]>0 && region.box[3]>0)
        assert.ok(json.images.some((img:{id:string})=>img.id===region.image_id))
        assert.equal((await request('/api/images/'+region.image_id,maker)).status,200)
      }
    }
    assert.deepEqual(sample.transitions.map((t:{status:string})=>t.status),['queued','processing','completed'])
    for (const path of ['users','audit','privacy','rules'])
      assert.equal((await request('/api/'+path,maker)).status,403)
    const createdUser=await request('/api/users',admin,{name:'Operator',email:'new@test.invalid',password,role:'consumer'}).then(r=>r.json())
    assert.ok(createdUser.id && !createdUser.password_hash)
    const accountUrl='/api/users/'+createdUser.id
    const session=await login(createdUser.email)
    assert.equal((await request(accountUrl,admin,{role:'msme'},'PATCH')).status,200)
    assert.equal((await request('/api/me',session)).status,401)
    assert.equal((await request(accountUrl,admin,{active:false},'PATCH')).status,200)
    assert.equal((await request('/api/login','',{email:createdUser.email,password})).status,401)
    assert.equal((await request(accountUrl,admin,{active:true},'PATCH')).status,200)
    const msme=await login(createdUser.email)
    assert.equal((await request('/api/me',msme).then(r=>r.json())).role,'msme')
    const privateReport='/api/analyses/'+sample.id
    for (const cookie of ['',other,msme,officer,admin,consumer]) {
      for(const url of [privateReport,privateReport+'/report.json',privateReport+'/report.pdf','/api/images/'+sampleReport.images[0].id]){
        const response=await request(url,cookie)
        assert.equal(response.status,cookie?404:401)
        assert.equal(response.headers.get('content-disposition'),null)
      }
    }
    for(const cookie of [maker,msme,consumer,officer]){
      assert.equal((await request('/api/users',cookie)).status,403)
      assert.equal((await request('/api/rules',cookie,{})).status,403)
    }
    for(const cookie of [consumer,admin]) assert.equal((await request('/api/analyses',cookie,{})).status,403)
    const issued=await request('/api/partner-keys',maker,{label:'test',scopes:['submit']}).then(r=>r.json())
    assert.ok(issued.token)
    assert.equal((await request('/api/partner-keys/'+issued.id,msme,{},'DELETE')).status,404)
    const row=await request('/api/rules',admin,{}).then(r=>r.json())
    const ruleUrl='/api/rules/'+row.version
    const pack={...row.pack,threshold:0.91}
    assert.equal((await request(ruleUrl,admin,{pack:{...pack,rules:[]},expected_digest:row.digest},'PUT')).status,422)
    const tested=await request(ruleUrl+'/validate',admin,{pack}).then(r=>r.json())
    assert.ok(tested.valid && tested.fixtures.length)
    const updated=await request(ruleUrl,admin,{pack,expected_digest:row.digest},'PUT').then(r=>r.json())
    const jpeg=await request('/api/analyses',msme,{name:'JPEG'}).then(r=>r.json())
    const jpg=new FormData()
    jpg.append('file',new Blob([fs.readFileSync('samples/crackers.jpg')]),'crackers.jpg')
    const jpegPath='/api/analyses/'+jpeg.id
    assert.equal((await request(jpegPath+'/images',msme,jpg)).status,200)
    const draftScan=await request(jpegPath+'/submit',msme,{}).then(r=>r.json())
    assert.equal(draftScan.status,'completed')
    assert.equal(draftScan.snapshot.version,1)
    assert.equal(draftScan.snapshot.pack.threshold,sampleReport.pack.threshold)
    for(const cookie of [maker,admin,consumer,officer]) assert.equal((await request(jpegPath+'/report.pdf',cookie)).status,404)
    const publish=ruleUrl+'/publish'
    assert.equal((await request(publish,admin,{expected_digest:updated.digest})).status,422)
    assert.equal((await request(publish,admin,{expected_digest:row.digest,reviewer_note:'stale'})).status,409)
    assert.equal((await request(publish,admin,{expected_digest:updated.digest,reviewer_note:'Fixtures checked'})).status,200)
    assert.deepEqual(await request(privateReport+'/report.json',maker).then(r=>r.json()),sampleReport)
    assert.equal((await request('/api/sample',maker,{}).then(r=>r.json())).version,2)
    const source='/api/analyses/'+sample.id
    const actor=await request('/api/me',officer).then(r=>r.json())
    assert.equal((await request(source+'/assign',maker,{inspector_id:actor.id})).status,200)
    const qty=sampleReport.fields.find((f:{key:string})=>f.key==='net_quantity')
    const correction={field_key:qty.key,value:'125',unit:'g',region_ids:qty.region_ids,note:'Check quantity'}
    const flag=await request(source+'/flags',officer,correction).then(r=>r.json()).then(a=>a.flags[0])
    const decide=source+'/flags/'+flag.id+'/decide'
    const decisionBody={decision:'accept',reason:'Inspected crop'}
    assert.equal((await request(decide,maker,decisionBody)).status,403)
    const decided=await request(decide,officer,decisionBody).then(r=>r.json())
    const revisionId=decided.flags[0].revision_id
    const revised=await request('/api/analyses/'+revisionId,officer).then(r=>r.json()).then(a=>a.snapshot)
    assert.equal(revised.version,sampleReport.version)
    assert.equal(revised.pack.threshold,sampleReport.pack.threshold)
    assert.equal(revised.revision.original_ocr_value,qty.value)
    assert.equal(revised.revision.override_value,'125')
    assert.equal(revised.revision.actor_id,actor.id)
    assert.ok(revised.revision.timestamp)
    assert.equal(revised.checks.find((c:{inputs:{key:string}[]})=>c.inputs.some(f=>f.key===qty.key)).inputs[0].value,'125')
    assert.equal((await request(decide,officer,decisionBody)).status,409)
    for (const decision of ['confirm','dismiss']) {
      const id=await request(source+'/flags',maker,{note:'Check label'}).then(r=>r.json()).then(a=>a.flags.at(-1).id)
      const result=await request(source+'/flags/'+id+'/decide',officer,{decision,reason:'Inspected'}).then(r=>r.json())
      assert.equal(result.flags.at(-1).status,decision==='confirm'?'confirmed':'dismissed')
    }
    const events=await request('/api/audit?q=review.override',admin).then(r=>r.json())
    assert.equal(events.length,1)
    assert.equal(events[0].target_id,revisionId)

    const batch = new FormData()
    batch.append('manifest', new Blob(['product_key,images\nok,x.png\nbad,x.png|x.png']), 'batch.csv')
    batch.append('paths', 'x.png')
    batch.append('images', new Blob([fs.readFileSync('samples/front.png')]), 'x.png')
    const result = await request('/api/batches', maker, batch).then(r => r.json())
    assert.deepEqual(result.counts, { completed: 1, rejected: 1 })
    const rows = '/api/batches/' + result.id + '/rows/'
    assert.equal((await request(rows + sample.id + '/retry', maker, {})).status, 404)
    assert.equal((await request(rows + result.rows[0].id + '/retry', maker, {})).status, 409)
    assert.equal((await request('/api/analytics?start=2026-02-30', maker)).status, 422)
    const empty = await request('/api/analytics?end=2000-01-01', admin).then(r => r.json())
    assert.deepEqual([empty.items, empty.rules, empty.trend], [[], [], []])
    const scale = '/api/scale/' + sample.id
    const reading = { connected: true, unit: 'g', gross: '100', tare: '10' }
    assert.equal((await request(scale, maker, { ...reading, tare: '' })).status, 422)
    assert.equal((await request(scale, maker, { ...reading, connected: false })).status, 409)
    assert.equal((await request(scale, maker, reading).then(r => r.json())).net, '90')
    assert.equal((await request('/api/nutrition/' + sample.id, other)).status, 404)
    const complaintBody = new FormData()
    complaintBody.append('images', new Blob([fs.readFileSync('samples/front.png')]), 'renamed.png')
    complaintBody.append('demo', 'true')
    complaintBody.append('request_id', 'repeatable-test')
    complaintBody.append('product', 'Synthetic complaint')
    complaintBody.append('issue', 'Check declaration')
    complaintBody.append('contact', 'private@test.invalid')
    assert.equal((await request('/api/complaints', consumer, complaintBody)).status, 422)
    complaintBody.set('contact_consent', 'on')
    complaintBody.set('region', 'Kerala')
    assert.equal((await request('/api/complaints', consumer, complaintBody)).status, 422)
    complaintBody.set('location_consent', 'on')
    const created = await request('/api/complaints', consumer, complaintBody)
    assert.equal(created.status, 201, await created.clone().text())
    const receipt = await created.json()
    const replay = await request('/api/complaints', consumer, complaintBody).then(r => r.json())
    assert.equal(replay.id, receipt.id)
    const stale = await request(`/api/complaints/${receipt.id}/triage`, officer, { revision: 0, status: 'In review', note: 'stale browser' })
    assert.equal(stale.status, 409)
    for (const cookie of [otherConsumer, maker, admin]) assert.ok([403, 404].includes((await request(`/api/complaints/${receipt.id}`, cookie)).status))
    assert.equal((await request(`/api/complaints/${receipt.id}/triage`, consumer, { status: 'Resolved', note: 'not authorised' })).status, 403)
    assert.equal((await request(`/api/complaints/${receipt.id}/triage`, officer, { revision: 1, status: 'Invented', note: 'invalid' })).status, 422)
    assert.equal((await request(`/api/complaints/${receipt.id}/triage`, officer, { revision: 1, status: 'Resolved', note: 'skip investigation' })).status, 422)
    assert.equal((await request(`/api/complaints/${receipt.id}/triage`, officer, { revision: 1, status: 'Investigating', note: 'Started', investigation: 'Examined uploaded label' })).status, 200)
    assert.equal((await request(`/api/complaints/${receipt.id}/triage`, officer, { revision: 2, status: 'Resolved', note: 'Completed', investigation: 'Recorded review conclusion' })).status, 200)
    assert.equal((await request(`/api/complaints/${receipt.id}/triage`, officer, { revision: 3, status: 'Investigating', note: 'reopen' })).status, 422)
    complaintBody.set('request_id', 'second')
    const second = await request('/api/complaints', consumer, complaintBody).then(r => r.json())
    const url = '/api/complaints/' + second.id
    const supervisor = await login('supervisor@test.invalid')
    assert.equal((await request(url, supervisor)).status, 404)
    assert.equal((await request(url, officer).then(r => r.json())).possible_duplicate, receipt.id)
    assert.equal((await request(url + '/triage', officer, { revision: 1, status: 'Duplicate', note: 'Same panels reviewed' })).status, 200)
    complaintBody.set('request_id', 'third')
    const third = await request('/api/complaints', consumer, complaintBody).then(r => r.json())
    const transfer = '/api/complaints/' + third.id
    assert.deepEqual(await request(transfer + '/triage', officer, { revision: 1, status: 'Escalated', note: 'Internal review', investigation: 'Check price' }).then(r => r.json()), { transferred: true })
    assert.equal((await request(transfer, officer)).status, 404)
    assert.equal((await request('/api/analyses/' + third.analysis_id, officer)).status, 404)
    assert.equal((await request(transfer, supervisor).then(r => r.json())).status, 'Escalated')
    await stop()
    await start({LABELSURE_PYTHON:'/nonexistent/labelsure-pdf'})
    const outage=await request(privateReport+'/report.pdf',maker)
    assert.equal(outage.status,503)
    assert.equal(outage.headers.get('content-disposition'),null)
    assert.deepEqual(await request(privateReport+'/report.json',maker).then(r=>r.json()),sampleReport)
    await stop()
    await start()
    assert.equal((await request(privateReport+'/report.pdf',maker)).status,200)
    assert.equal((await request(transfer, supervisor)).status, 200)
    assert.deepEqual(await request(`/api/analyses/${sample.id}/report.json`, maker).then(r => r.json()), sampleReport)
    const savedReceipt = await request(`/api/complaints/${receipt.id}`, consumer).then(r => r.json())
    assert.equal(savedReceipt.status, 'Resolved')
    assert.equal(savedReceipt.history.length, 3)
    assert.equal((await request(`/api/images/${uploaded.id}`, maker)).status, 200)
    assert.equal((fs.statSync(path.join(directory, 'state.bin')).mode & 0o777), 0o600)
    assert.equal((await request('/api/privacy',admin,{days:0},'PUT')).status,422)
    assert.equal((await request('/api/privacy',admin,{days:30},'PUT')).status,200)
    const erase='/api/privacy/'+sample.id
    assert.equal((await request(erase,admin,{confirm:sample.id,count:1},'DELETE')).status,409)
    assert.equal((await request(erase,admin,{confirm:sample.id,count:2},'DELETE').then(r=>r.json())).cleanup,'confirmed')
    assert.equal((await request('/api/analyses/'+revisionId,officer)).status,404)
    assert.equal((await request('/api/images/'+sampleReport.images[0].id,maker)).status,404)
    const audit=await request('/api/audit',admin).then(r=>r.json())
    for (const action of ['rules.publish','session.login','complaint.triage','review.override','export.pdf','export.json','record.delete','user.suspend'])
      assert.ok(audit.some((e:{action:string})=>e.action===action),action)
    await stop()
    await start({ OCR_ENGINE: 'unavailable' })
    const failed = await request('/api/sample', maker, {}).then(r => r.json())
    assert.equal(failed.status, 'failed')
    const retry = '/api/analyses/' + failed.id + '/retry'
    assert.equal((await request(retry, other, {})).status, 404)
    for (let attempt = 0; attempt < 2; attempt++)
      assert.equal((await request(retry, maker, {}).then(r => r.json())).status, 'failed')
    assert.equal((await request(retry, maker, {})).status, 409)
    await stop()
    const file=path.join(directory,'state.bin')
    const state=deserialize(fs.readFileSync(file))
    state.data.ruleSets.clear()
    fs.writeFileSync(file,serialize(state))
    await start()
    const unavailable=await request('/api/sample',maker,{}).then(r=>r.json())
    assert.equal(unavailable.status,'failed')
    assert.equal(unavailable.stage,'Rules unavailable')
    assert.equal(unavailable.snapshot,null)
    assert.equal((await request('/api/rules',admin,{})).status,409)
    assert.equal((await request('/api/privacy',admin).then(r=>r.json())).days,30)
    await stop()
    // No sample files in this temporary working directory. Never reveal the failing path.
    await start({},directory)
    const unexpected=await request('/api/sample',maker,{})
    assert.equal(unexpected.status,500)
    const safe=await unexpected.json()
    assert.equal(safe.ref,unexpected.headers.get('x-trace-id'))
    assert.ok(safe.detail.includes(safe.ref))
    assert.doesNotMatch(JSON.stringify(safe),/ENOENT|stack|samples|node-http/)
    await request('/api/logout', maker, {})
    assert.equal((await request('/api/me', maker)).status, 401)
    await stop()
    for(const secret of [password,issued.token,...[maker,msme,consumer,officer,admin].map(c=>c.split('=')[1])])
      assert.ok(!logs.includes(secret),'Sensitive value found in server output')
    assert.doesNotMatch(logs,/iVBORw0KGgo|\/9j\/|PNG\r\n|data:image|ls_session=|Bearer |password_hash/i)
  } finally { await stop(); fs.rmSync(directory, { recursive: true, force: true }) }
})
