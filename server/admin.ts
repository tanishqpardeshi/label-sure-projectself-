import type { Express, Request, Response } from 'express'
import { hashPassword } from './auth.ts'
import { audit, db, pendingCleanup, ROLES, uid, type Role, type User } from './store.ts'

function account({id,email,name,role,active}: User) {
  return {id,email,name,role,active}
}

export function removeImage(id: string) {
  const image = db.images.get(id)
  if (!image) return
  db.blobs.delete(image.storage_key)
  if (typeof image.info.original_storage_key === 'string') db.blobs.delete(image.info.original_storage_key)
  db.images.delete(id)
}

function family(root: string) {
  const ids = new Set([root])
  for (const id of ids) for (const a of db.analyses.values())
    if (a.parent_id === id && a.kind === 'revision') ids.add(a.id)
  return ids
}

export function removeRecords(ids: Set<string>, actor: string) {
  for (const img of db.images.values()) if (ids.has(img.analysis_id)) removeImage(img.id)
  for (const f of db.flags.values()) if (ids.has(f.analysis_id)) db.flags.delete(f.id)
  for (const r of db.records.values()) {
    if (r.kind === 'op_batch') r.data.rows = (r.data.rows as {id:string}[]).filter(row=>!ids.has(row.id))
    if (r.analysis_id && ids.has(r.analysis_id)) {
      if (r.unique_key) db.uniqueRecords.delete(r.unique_key)
      db.records.delete(r.id)
    }
  }
  for (const id of ids) {
    db.analyses.delete(id)
    audit(actor,'record.delete',id)
  }
}

export function adminRoutes(app: Express, requireUser: (req: Request,res: Response,roles: Role[])=>User|null) {
  app.use(['/api/users','/api/audit','/api/privacy'],(req,res,next)=>{
    const actor = requireUser(req,res,['maintainer'])
    if (actor) { res.locals.actor = actor.id; next() }
  })
  app.get('/api/audit',(req,res)=>{
    const query = String(req.query.q || '').trim().toLowerCase()
    const events = db.audits.filter(e=>[e.action,e.target_id,e.actor_id,e.created_at].join(' ').toLowerCase().includes(query))
    res.json(events.reverse())
  })
  app.get('/api/users',(_req,res)=>res.json(Array.from(db.users.values(),account)))
  app.post('/api/users',async(req,res,next)=>{
    const email = String(req.body?.email || '').trim().toLowerCase()
    const name = String(req.body?.name || '').trim()
    const {role,password} = req.body || {}
    if (!name || name.length>100 || email.length>254 || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email) ||
        email.endsWith('@demo.invalid') || !ROLES.includes(role) ||
        typeof password!=='string' || password.length<12 || password.length>256)
      return res.status(422).json({detail:'Check name, email, role and password (12–256 characters).'})
    try {
      const password_hash = await hashPassword(password)
      if (!requireUser(req,res,['maintainer'])) return
      if (Array.from(db.users.values()).some(u=>u.email===email))
        return res.status(409).json({detail:'Email already in use.'})
      const u = {id:uid(),name,email,role,password_hash,active:true,prefs:{assignment:true,batch:true,review:true,rules:true}}
      db.users.set(u.id,u)
      audit(res.locals.actor,'user.provision.'+role,u.id)
      res.status(201).json(account(u))
    } catch(error) { next(error) }
  })
  app.patch('/api/users/:id',(req,res)=>{
    const u = db.users.get(req.params.id)
    if (!u) return res.status(404).json({detail:'Not found.'})
    if (u.id===res.locals.actor || u.email.endsWith('@demo.invalid'))
      return res.status(409).json({detail:'Your own access and demo identities are protected.'})
    const {role=u.role,active=u.active} = req.body || {}
    if (!ROLES.includes(role) || typeof active!=='boolean') return res.status(422).json({detail:'Invalid role or status.'})
    if (role!==u.role) audit(res.locals.actor,'user.role.'+u.role+'.'+role,u.id)
    if (active!==u.active) audit(res.locals.actor,active?'user.reactivate':'user.suspend',u.id)
    u.role=role
    u.active=active
    for (const session of db.sessions.values()) if (session.user_id===u.id) db.sessions.delete(session.id)
    for (const r of db.records.values()) if (r.owner_id===u.id && r.kind==='op_token') r.data.revoked=true
    res.json(account(u))
  })
  app.get('/api/privacy',(_req,res)=>{
    const days = db.retentionDays
    const records = Array.from(db.analyses.values()).filter(a=>a.kind!=='revision').map(a=>({
      id:a.id, created_at:a.created_at, kind:a.kind, status:a.status, count:family(a.id).size,
      expired:days!==null && Date.parse(a.created_at)<=Date.now()-days*86400000
    }))
    res.json({days,records,pending:pendingCleanup()})
  })
  app.post('/api/privacy/cleanup',(_req,res)=>{
    res.locals.retryCleanup=true
    audit(res.locals.actor,'privacy.cleanup.retry',String(pendingCleanup()))
    res.json({cleanup:'confirmed'})
  })
  app.put('/api/privacy',(req,res)=>{
    const days=req.body?.days
    if (!Number.isInteger(days) || days<1 || days>3650) return res.status(422).json({detail:'Use 1–3650 days.'})
    db.retentionDays=days
    audit(res.locals.actor,'privacy.retention',String(days))
    res.json({days})
  })
  app.delete('/api/privacy/:id',(req,res)=>{
    const a=db.analyses.get(req.params.id)
    if (!a || a.kind==='revision') return res.status(404).json({detail:'Not found.'})
    const ids=family(a.id)
    if (req.body?.confirm!==a.id || req.body?.count!==ids.size || ['processing','queued'].includes(a.status))
      return res.status(409).json({detail:'Check the record and revision count. Running scans cannot be deleted.'})
    removeRecords(ids,res.locals.actor)
    // Response middleware commits metadata and verifies object removal before sending success.
    res.json({deleted:ids.size,cleanup:'confirmed'})
  })
}
