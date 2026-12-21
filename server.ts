import { failRun, runPipeline } from './server/pipeline.ts'
import { adminRoutes, removeImage } from './server/admin.ts'
import { integrationStatus } from './server/integrations.ts'
import { WriteConflict } from './server/remote.ts'
import { apiGuard, demoAccounts } from './server/security.ts'
import { ROLES } from './server/store.ts'
import { verifyPassword } from './server/auth.ts'
import { prepareImage, recognizeImage } from './server/ocr.ts'
import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import express from 'express'
import type { NextFunction, Request, Response } from 'express'
import cookieParser from 'cookie-parser'
import multer from 'multer'
import { createServer as createViteServer } from 'vite'
import { DEFAULT_PERSPECTIVE, PACKAGES, REGIONS, TILES, VIEWS, guide } from './server/catalog.ts'
import { DISCLAIMER, UNITS, WATERMARK, evaluate, validatePack } from './server/engine.ts'
import type { FieldItem, Pack, RegionItem } from './server/engine.ts'
import { renderReportPdf } from './server/pdf.ts'
import {
  accessibleAnalysis,
  activeRuleSet,
  addUniqueRecord,
  analysisImages,
  audit,
  bootstrap,
  initializeStorage,
  refreshStorage,
  persist,
  db,
  detail,
  digest,
  imageData,
  notify,
  now,
  packDigest,
  publicUser,
  scopedAnalyses,
  summary,
  uid,
} from './server/store.ts'
import type { AnalysisRow, FlagRow, GenericRecord, ImageRow, Role, RuleSetRow, User } from './server/store.ts'
import { compareCodes, extractFields, isValidImage, parseNutrition } from './server/vision.ts'
import type { OcrResult } from './server/vision.ts'

const SCAN_ROLES: Role[] = ['manufacturer', 'msme', 'inspector']
const DEMO_ENABLED = demoAccounts(process.env)
const MAX_IMAGES = Number(process.env.MAX_IMAGES || 6)
const MAX_IMAGE_BYTES = Number(process.env.MAX_IMAGE_BYTES || 10485760)
const REGION_MIN_COUNT = Math.max(3, Number(process.env.REGION_MIN_COUNT || 5))
const PORT = Number(process.env.PORT || 3000)
const PARTNER_QUOTA = 20
const production = process.env.NODE_ENV === 'production'
const SESSION_MS = production ? Number(process.env.SESSION_TTL_SECONDS) * 1000 : 43200000
function sessionKey(token: string) {
  return production ? crypto.createHmac('sha256', process.env.SESSION_SECRET!).update(token).digest('hex') : digest(token)
}
function enabled(user: User) {
  return user.active === true && ROLES.includes(user.role) && (DEMO_ENABLED || !user.email.endsWith('@demo.invalid'))
}
const LABELS: Record<string, string> = {
  net_quantity: 'Net quantity',
  mrp: 'MRP',
  manufacture_date: 'Manufacture date',
  use_by: 'Use by',
  best_before: 'Best before',
  packing_date: 'Packing date',
  import_date: 'Import date',
  product_name: 'Product name',
  batch: 'Batch or lot',
}

const remote = process.env.LABELSURE_STORAGE === 'postgres-s3'
await initializeStorage()
bootstrap()
try { await persist() } catch (error) {
  if (!(error instanceof WriteConflict)) throw error
  await refreshStorage()
}

const upload = multer({
  storage: multer.memoryStorage(),
  limits: { fileSize: MAX_IMAGE_BYTES + 1, files: 100 },
})

const app = express()
app.enable('case sensitive routing')
if (production) app.use('/api', apiGuard(process.env.APP_ORIGIN!))
app.use(cookieParser())
app.use(express.json({ limit: '2mb' }))

// Isolate the mutable maps per process. Other processes compete only at SQL commit.
// Never replay an arbitrary mutation after a conflict.
let tail = Promise.resolve()
app.use((req, res, next) => {
  if (!req.path.startsWith('/api/')) return next()
  const prior = tail
  let release = () => {}
  if (remote) tail = new Promise<void>(resolve => { release = resolve })
  const end = res.end.bind(res)
  function fail(error: unknown) {
    if (res.headersSent) return res.destroy()
    const conflict = error instanceof WriteConflict
    res.statusCode = conflict ? 409 : 503
    for (const header of ['Content-Length','Content-Disposition','Set-Cookie','ETag']) res.removeHeader(header)
    res.setHeader('Content-Type','application/json')
    end(JSON.stringify({ detail: conflict ? 'Data changed. Reload before retrying.' : 'Storage unavailable. Contact the operator.' }))
  }
  res.end = ((...args: Parameters<typeof res.end>) => {
    const save = remote && !res.locals.exported && ['GET','HEAD','OPTIONS'].includes(req.method) ? Promise.resolve() : persist(res.locals.retryCleanup===true)
    void save.then(() => end(...args), fail).finally(release)
    return res
  }) as typeof res.end
  if (!remote) return next()
  void prior.then(() => refreshStorage()).then(() => {
    if (req.aborted || res.destroyed) return release()
    next()
  }, error => { release(); fail(error) })
})

app.use((req: Request, res: Response, next: NextFunction) => {
  const ref = uid().slice(0, 12)
  res.setHeader('X-Trace-Id', ref)
  const json=res.json.bind(res)
  res.json=body=>json(res.statusCode===403 ? {detail:'Access denied.'} : res.statusCode===404 ? {detail:'Not found.'} : body)
  res.setHeader('Cache-Control', 'private, no-store')
  res.setHeader('X-Content-Type-Options', 'nosniff')
  res.setHeader('Referrer-Policy', 'no-referrer')

  if (req.path.startsWith('/api/') && !req.path.startsWith('/api/v1/') && !['GET', 'HEAD', 'OPTIONS'].includes(req.method)) {
    const origin = req.headers.origin
    const host = (req.headers['x-forwarded-host'] as string | undefined)?.split(',')[0]?.trim() || req.headers.host
    let originOk = true
    if (origin && origin !== process.env.APP_ORIGIN) {
      try {
        originOk = new URL(origin).host === host
      } catch {
        originOk = false
      }
    }
    if (req.headers['x-labelsure'] !== '1' || !originOk) {
      res.status(403).json({ detail: 'Reload this page before submitting.' })
      return
    }
  }
  next()
})

function currentUser(req: Request): User | null {
  const raw = req.cookies?.ls_session
  if (typeof raw !== 'string' || !raw) return null
  const session = db.sessions.get(sessionKey(raw))
  if (!session || session.expires_at <= now()) return null
  const user = db.users.get(session.user_id)
  return user && enabled(user) ? user : null
}

function requireUser(req: Request, res: Response, roles?: Role[]): User | null {
  const user = currentUser(req)
  if (!user) {
    res.status(401).json({ detail: 'Sign in to continue.' })
    return null
  }
  if (roles && !roles.includes(user.role)) {
    res.status(403).json({ detail: 'This operation is unavailable for your account.' })
    return null
  }
  return user
}

function issueSession(user: User, req: Request, res: Response) {
  const old = req.cookies?.ls_session
  if (typeof old === 'string' && old) db.sessions.delete(sessionKey(old))
  const token = crypto.randomBytes(24).toString('base64url')
  const expiresAt = new Date(Date.now() + SESSION_MS).toISOString()
  db.sessions.set(sessionKey(token), { id: sessionKey(token), user_id: user.id, expires_at: expiresAt })
  audit(user.id, 'session.login', user.id)
  res.cookie('ls_session', token, {
    maxAge: SESSION_MS,
    httpOnly: true,
    secure: process.env.COOKIE_SECURE === 'true',
    sameSite: production ? 'strict' : 'lax',
    path: '/',
  })
  return publicUser(user)
}

function indiaPrefs(user: User) {
  const existing = Array.from(db.records.values()).find((r) => r.owner_id === user.id && r.kind === 'india_preferences')
  return {
    perspective: DEFAULT_PERSPECTIVE[user.role],
    package: 'Unknown',
    online: false,
    category: 'Unknown',
    origin: 'unknown',
    region: '',
    date: new Date().toISOString().slice(0, 10),
    exception: '',
    ...(existing?.data ?? {}),
  }
}

function setIndiaPrefs(user: User, patch: Record<string, unknown>) {
  const key = `india:${user.id}`
  const existingId = db.uniqueRecords.get(key)
  let rec = existingId ? db.records.get(existingId) : undefined
  if (!rec) {
    rec = addUniqueRecord(user.id, 'india_preferences', key, {})!
  }
  rec.data = { ...rec.data, ...patch }
  audit(user.id, 'india.preferences', user.id)
}

function calendarDate(value: unknown): value is string {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const date = new Date(value)
  return Number.isFinite(date.valueOf()) && date.toISOString().slice(0, 10) === value
}

function indiaHistory(viewer?: User): Array<Record<string, unknown> & { id: string; created_at: string }> {
  const changes = new Map<string, GenericRecord>()
  for (const row of db.records.values()) {
    if (row.kind !== 'india_notice' || !row.data.target) continue
    const review = db.records.get(db.uniqueRecords.get('india-review:' + row.id) ?? '')
    if (review?.data.state === 'accepted') changes.set(String(row.data.target), row)
  }
  return Array.from(db.records.values())
    .filter((r) => r.kind === 'india_notice')
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .map((r) => {
      const review = db.records.get(db.uniqueRecords.get('india-review:' + r.id) ?? '')
      const change = changes.get(r.id)
      return { ...r.data, id: r.id, created_at: r.created_at,
        retired_from: change?.data.start, retired_by: change?.data.version, retirement: change?.data.action,
        state: review?.data.state ?? (r.data.version ? 'pending' : 'legacy draft'),
        reviewer: review?.data.reviewer, reason: review?.data.reason, reviewed_at: review?.created_at,
        ...(viewer?.role === 'maintainer' ? { can_review: !review && !!r.data.version && viewer.id !== r.owner_id } : {}) }
    })
    .filter(n => viewer?.role === 'maintainer' || (n.state === 'accepted' && db.records.get(n.id)?.data.action !== 'withdraw'))
}

function createAnalysis(user: User, name: string, context: Record<string, unknown>, kind: AnalysisRow['kind'] = 'standard'): AnalysisRow {
  const ts = now()
  const a: AnalysisRow = {
    id: uid(),
    owner_id: user.id,
    assigned_id: null,
    kind,
    name: (name || '').trim() || 'Untitled package',
    context: {
      category: 'Unknown',
      origin: 'unknown',
      jurisdiction: 'IN',
      exception: '',
      region: '',
      ...context,
      date: String(context.date || ts.slice(0, 10)),
    },
    created_at: ts,
    updated_at: ts,
    status: 'draft',
    stage: 'Waiting for images',
    error: '',
    version: null,
    outcome: '',
    needs_review: false,
    parent_id: null,
    snapshot: null,
  }
  db.analyses.set(a.id, a)
  return a
}

function attachImage(a: AnalysisRow, buf: Buffer, filename: string, panel: string, rotation = 0, crop: number[] | null = null): ImageRow {
  if (a.status !== 'draft') throw { status: 409, message: 'Create a rescan to change submitted photos.' }
  if (analysisImages(a.id).length >= MAX_IMAGES) throw { status: 422, message: `Use up to ${MAX_IMAGES} images per product.` }
  const check = isValidImage(buf)
  if (!check.ok) throw { status: 422, message: check.error }
  const safeName = path.basename((filename || '').replace(/\\/g, '/')) || 'image.png'
  let prepared: ReturnType<typeof prepareImage>
  try { prepared = prepareImage(buf, safeName, rotation, crop) }
  catch { throw { status: 422, message: 'Check the image, crop and rotation. Use an intact PNG or JPEG.' } }
  const key = uid()
  const originalKey = uid()
  db.blobs.set(originalKey, buf)
  db.blobs.set(key, prepared.display)
  const img: ImageRow = {
    id: uid(),
    analysis_id: a.id,
    filename: safeName,
    panel: panel || 'Other',
    size_bytes: buf.length,
    media_type: 'image/png',
    info: { ...prepared.metadata, original_storage_key: originalKey },
    status: 'ready',
    storage_key: key,
    created_at: now(),
  }
  db.images.set(img.id, img)
  a.updated_at = now()
  return img
}

// Multi-panel requests create their draft and images together. A bad later
// panel must not strand the earlier panels or a partially populated draft.
function attachPanels(a:AnalysisRow, files:Express.Multer.File[]) {
  try {
    if (!files.length) throw {status:422,message:'Provide 1–6 images.'}
    files.forEach((f,i)=>attachImage(a,f.buffer,f.originalname,['front','back'][i] || 'other'))
  } catch(error) {
    for (const image of analysisImages(a.id)) removeImage(image.id)
    db.analyses.delete(a.id)
    throw error
  }
}

async function processAnalysis(a: AnalysisRow) {
  const photos = analysisImages(a.id)
  if (!photos.length) throw { status: 422, message: 'Add at least one readable image before submitting.' }
  await runPipeline(a,async()=>{if(!remote) await persist()},()=>readPanels(a,photos))
  checkBatchDone(a)
}

async function readPanels(a:AnalysisRow,photos:ImageRow[]) {
  const active = a.version === null ? activeRuleSet() : db.ruleSets.get(a.version)
  if (!active || !['published','archived'].includes(active.state) || !validatePack(active.pack,active.version).valid)
    return failRun(a,'Rules unavailable','No valid published rules. Retry after administrator review.')
  const owner = db.users.get(a.owner_id)!
  const prefs = indiaPrefs(owner)
  a.context = {
    ...a.context,
    perspective: prefs.perspective,
    package: a.context.package || prefs.package,
    online: a.context.sales_channel === 'unknown' ? null : a.context.online ?? (prefs.online || a.context.source === 'partner sandbox'),
    guidance_version: 'IN-1',
    reference_notes: indiaHistory().filter(
      (n) =>
        (!n.retired_from || String(a.context.date) < String(n.retired_from)) &&
        calendarDate(a.context.date) && String(n.start) <= String(a.context.date) &&
        (!n.end || String(n.end) >= String(a.context.date)) &&
        (!n.region || String(n.region) === String(a.context.region ?? '')),
    ),
  }
  a.version = active.version
  a.stage = 'Reading panels'
  a.error = ''
  db.heartbeat = now()
  if (!remote) await persist()

  const results: OcrResult[] = []
  const notices: string[] = []
  for (const img of photos) {
    const blob = db.blobs.get(img.storage_key) ?? Buffer.alloc(0)
    img.status = 'processing'
    let result: OcrResult
    try {
      if (!blob.length) throw Error('Missing panel. Restore storage or rescan.')
      result = await recognizeImage(blob, img.id, img.info)
      if (!Array.isArray(result.codes) || !Array.isArray(result.lines) || result.lines.some(line =>
        line.image_id !== img.id || typeof line.text !== 'string' ||
        (line.confidence !== null && (!Number.isFinite(line.confidence) || line.confidence < 0 || line.confidence > 1))))
        throw Error('Invalid OCR response. Retry the scan.')
    }
    catch {
      img.status = 'failed'
      return failRun(a,'OCR failed','OCR unavailable or invalid. Retry or contact the operator.')
    }
    img.status = 'completed'
    if (!remote) await persist()
    if (result.lines.length === 0) {
      notices.push(`No readable text on ${img.panel}. Retake in even light with the label in focus.`)
    }
    if (img.info.crop) {
      notices.push(`${img.panel} uses a selected crop. Check coverage before relying on a reading.`)
    }
    results.push(result)
  }

  const regions: RegionItem[] = results.flatMap((r) => r.lines)
  a.raw_ocr = regions.map(r=>r.text)
  if (!regions.some(r=>r.text.trim())) return failRun(a,'No readable text','Retake the label in even light and check focus.')
  let fields:FieldItem[]
  try { fields=extractFields(results) }
  catch { return failRun(a,'Extraction failed','Raw OCR retained. Retry field extraction.') }
  if (!fields.length) return failRun(a,'Extraction failed','No fields identified. Review raw OCR or retake the label.')
  if (fields.some((f) => f.issue.toLowerCase().includes('conflict'))) {
    notices.push('Conflicting values detected. Check that all photos show the same product.')
  }
  const decision = evaluate(active.pack, fields, a.context, regions)
  const india = guide(a.context, fields)
  a.context.reference_notes = (a.context.reference_notes as Record<string, unknown>[]).filter(note =>
    india.some(rule => rule.id === note.rule && rule.status !== 'Excluded'))
  const snapshot: Record<string, unknown> = {
    ...decision,
    id: a.id,
    name: a.name,
    created_at: a.created_at,
    completed_at: now(),
    version: a.version,
    rule_set_version: a.version,
    mode: 'demo',
    context: structuredClone(a.context),
    pack: structuredClone(active.pack),
    images: photos.map(imageData),
    fields,
    regions,
    codes: compareCodes(results, fields),
    engines: results.map((r) => r.engine),
    notices,
    parent_id: a.parent_id,
    revision: null,
    watermark: WATERMARK,
    disclaimer: DISCLAIMER,
    india,
  }
  a.snapshot = snapshot
  a.outcome = decision.outcome
  a.needs_review = decision.needs_review
  a.updated_at = now()
}

function checkBatchDone(a: AnalysisRow) {
  const batchId = a.context.batch_id
  if (!batchId || a.kind !== 'standard') return
  const b = db.records.get(String(batchId))
  if (!b || b.kind !== 'op_batch') return
  const info = batchInfo(b)
  if (info.done === info.total) {
    const c = info.counts
    notify(
      a.owner_id,
      'batch',
      `Batch ${b.id.slice(0, 8)} finished. ${c.completed ?? 0} completed, ${c.failed ?? 0} failed, ${c.rejected ?? 0} rejected and ${c.cancelled ?? 0} cancelled.`,
      `batch:${b.id}`,
    )
  }
}

function batchRows(b: GenericRecord) {
  const rows = (b.data.rows as Array<Record<string, unknown>>) ?? []
  return rows.map((row) => {
    const a = row.id ? db.analyses.get(String(row.id)) : undefined
    if (!a || a.owner_id !== b.owner_id || a.context.batch_id !== b.id) {
      return { ...row, status: 'rejected', error: row.error || 'Record unavailable.', id: null }
    }
    return { ...row, status: a.status, error: a.error, outcome: a.outcome, needs_review: a.needs_review, version: a.version }
  })
}

function batchInfo(b: GenericRecord, page = 1, limit = 10) {
  const rows = batchRows(b)
  const counts: Record<string, number> = {}
  for (const r of rows) counts[String(r.status)] = (counts[String(r.status)] ?? 0) + 1
  const done = ['rejected', 'failed', 'completed', 'cancelled'].reduce((s, k) => s + (counts[k] ?? 0), 0)
  return {
    id: b.id,
    created_at: b.created_at,
    counts,
    total: rows.length,
    done,
    page,
    limit,
    rows: rows.slice((page - 1) * limit, page * limit),
  }
}

function parseManifest(content: Buffer, paths: string[]) {
  if (content.length > 65536) throw { status: 413, message: 'Use a UTF-8 CSV smaller than 64 KiB.' }
  const text = content.toString('utf8').replace(/^\uFEFF/, '')
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0)
  if (lines.length < 2 || lines.length > 51) throw { status: 422, message: 'Provide a header row and 1–50 product rows.' }
  const splitCsv = (line: string) => {
    const out: string[] = []
    let cur = '', inQ = false
    for (let i = 0; i < line.length; i++) {
      const ch = line[i]
      if (ch === '"') {
        if (inQ && line[i + 1] === '"') { cur += '"'; i++ }
        else inQ = !inQ
      } else if (ch === ',' && !inQ) {
        out.push(cur); cur = ''
      } else cur += ch
    }
    out.push(cur)
    return out
  }
  const header = splitCsv(lines[0]).map((h) => h.trim())
  const allowed = new Set(['product_key', 'name', 'images', 'category', 'origin'])
  if (new Set(header).size !== header.length || !header.includes('product_key') || !header.includes('images') || header.some((h) => !allowed.has(h))) {
    throw { status: 422, message: 'Required headers are product_key and images. Optional headers are name, category and origin.' }
  }
  const rawRows = lines.slice(1, 51).map((line) => {
    const cells = splitCsv(line)
    const obj: Record<string, string> = {}
    header.forEach((h, idx) => { obj[h] = (cells[idx] ?? '').trim() })
    return obj
  })
  const keyCounts = new Map<string, number>()
  for (const r of rawRows) keyCounts.set(r.product_key, (keyCounts.get(r.product_key) ?? 0) + 1)
  return rawRows.map((row) => {
    const key = row.product_key || ''
    const name = row.name || key
    const category = row.category || 'Food'
    const origin = (row.origin || 'unknown').toLowerCase()
    const files = (row.images || '').split('|').map((s) => s.trim()).filter(Boolean)
    let error = ''
    const indices: number[] = []
    if (!/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$/.test(key)) error = 'Enter a product key of 1–64 letters, numbers, dots, underscores or dashes.'
    else if ((keyCounts.get(key) ?? 0) > 1) error = 'Duplicate key. Use one row per product.'
    else if (!['unknown', 'imported', 'domestic'].includes(origin)) error = 'Check origin.'
    else if (new Set(files).size !== files.length || files.length < 1 || files.length > 6) error = 'Map 1–6 different panels for this product.'
    else {
      for (const f of files) {
        const idx = paths.indexOf(f)
        if (idx !== paths.lastIndexOf(f)) { error = 'Ambiguous image path.'; break }
        if (idx === -1) { error = `Missing image — ${f}`; break }
        indices.push(idx)
      }
    }
    return { product_key: key.slice(0, 64), name: name.slice(0, 120), category: category.slice(0, 50), origin, files, indices: error ? [] : indices, error }
  })
}

function versionDto(r: RuleSetRow) {
  return {
    version: r.version,
    pack: r.pack,
    state: r.state,
    created_at: r.created_at,
    reviewer: r.reviewer,
    reviewer_note: r.reviewer_note,
    published_at: r.published_at,
    digest: packDigest(r.pack),
  }
}

function sendErr(res: Response, err: unknown) {
  const e = err as { status?: number; message?: string }
  if (err instanceof SyntaxError) return res.status(422).json({detail:'Invalid input format.'})
  if (e?.status && [409,413,422].includes(e.status)) return res.status(e.status).json({detail:e.message})
  const ref = res.getHeader('X-Trace-Id') || uid().slice(0,12)
  console.error('Request failed',ref)
  res.status(500).json({detail:'Could not complete request. Reference '+ref+'.',ref})
}

adminRoutes(app, requireUser)

// --- Health & capabilities ---
app.get('/health', (_req, res) => {
  res.json({ database: process.env.LABELSURE_STORAGE || 'local', worker: 'online' })
})

app.get('/api/demo', (_req, res) => {
  res.json({ enabled: DEMO_ENABLED, oidc: false })
})

app.post('/api/demo', (req, res) => {
  if (!DEMO_ENABLED) return res.status(404).json({ detail: 'Demo sign-in is disabled.' })
  const role = String(req.body?.role || '')
  const user = Array.from(db.users.values()).find((u) => u.role === role && u.email === `${role}@demo.invalid`)
  if (!user || !enabled(user)) return res.status(403).json({ detail: 'This demonstration identity is unavailable.' })
  res.json(issueSession(user, req, res))
})

const loginAttempts = new Map<string, { count: number; until: number }>()
app.post('/api/login', async (req, res) => {
  const email = String(req.body?.email || '').trim().toLowerCase()
  const key = req.ip || 'unknown'
  const time = Date.now()
  for (const [id, entry] of loginAttempts) if (entry.until <= time) loginAttempts.delete(id)
  const attempt = loginAttempts.get(key) || { count: 0, until: time + 15 * 60 * 1000 }
  if (attempt.count >= 10) return res.status(429).json({ detail: 'Too many sign-in attempts. Try again in 15 minutes.' })
  attempt.count++
  loginAttempts.set(key, attempt)
  const user = Array.from(db.users.values()).find(u => u.email === email && enabled(u))
  try {
    const valid = await verifyPassword(String(req.body?.password || ''), user?.password_hash)
    if (!user || !valid || !enabled(user)) {
      audit(null, 'session.denied', 'login')
      return res.status(401).json({ detail: 'Email or password is incorrect.' })
    }
    loginAttempts.delete(key)
    res.json(issueSession(user, req, res))
  } catch { res.status(503).json({ detail: 'Sign-in unavailable. Try again.' }) }
})

app.post('/api/logout', (req, res) => {
  const raw = req.cookies?.ls_session
  if (typeof raw === 'string' && raw) {
    const sess = db.sessions.get(sessionKey(raw))
    if (sess) { audit(sess.user_id, 'session.logout', sess.user_id); db.sessions.delete(sessionKey(raw)) }
  }
  res.clearCookie('ls_session', { secure: process.env.COOKIE_SECURE === 'true', httpOnly: true, sameSite: production ? 'strict' : 'lax', path: '/' })
  res.json({ ok: true })
})

app.get('/api/me', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  res.json(publicUser(user))
})

app.patch('/api/me', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  if (typeof req.body?.name === 'string' && req.body.name.trim()) user.name = req.body.name.trim().slice(0, 70)
  if (req.body?.prefs && typeof req.body.prefs === 'object') {
    for (const k of ['assignment', 'review', 'batch', 'rules'] as const) {
      if (typeof req.body.prefs[k] === 'boolean') user.prefs[k] = req.body.prefs[k]
    }
  }
  audit(user.id, 'account.preferences', user.id)
  res.json(publicUser(user))
})

app.get('/api/capabilities', (req, res) => {
  if (!requireUser(req, res)) return
  const active = activeRuleSet()
  res.json({ version: active?.version ?? null, reviewed: false, scripts: ['English', 'Hindi (Devanagari)'] })
})

app.get('/api/readiness', (req, res) => {
  if (!requireUser(req, res, ['maintainer'])) return
  res.json({
    integrations: integrationStatus(),
    items: [
      { name: 'Worker', status: 'online', details: 'Asynchronous local OCR; interrupted scans become retryable failures on restart.' },
      { name: 'Rule library', status: 'Demo only', details: 'No reviewed rule pack has been approved.' },
      { name: 'Private storage', status: process.env.LABELSURE_STORAGE || 'local', details: remote ? 'PostgreSQL revision checks and private object storage.' : 'Local single-writer checkpoint.' },
      { name: 'OCR engine', status: 'Local Tesseract', details: 'Uploads use the shared Python decoder, English/Hindi models and real OCR; failures are reported on the inspection.' },
      { name: 'Product identity', status: 'Sandbox', details: 'Synthetic catalogue only.' },
      { name: 'Marketplace', status: 'Sandbox', details: 'No authorised live partner configured.' },
      { name: 'Weighing', status: 'Simulator', details: 'Hardware and reviewed tolerance required.' },
      { name: 'Nutrition scoring', status: 'Disabled', details: 'Requires a reviewed rubric.' },
    ],
  })
})

app.get('/api/regions', (_req, res) => {
  res.json(REGIONS)
})

app.get('/api/notifications', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const list = Array.from(db.records.values())
    .filter((r) => r.owner_id === user.id && r.kind === 'notification')
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .map((r) => ({ id: r.id, message: r.data.message, created_at: r.created_at, read: r.data.read, analysis_id: r.analysis_id }))
  res.json(list)
})

app.post('/api/notifications/:id/read', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const row = db.records.get(req.params.id)
  if (!row || row.owner_id !== user.id || row.kind !== 'notification') return res.status(404).json({ detail: 'Notification unavailable.' })
  row.data = { ...row.data, read: true }
  res.json({ id: row.id, message: row.data.message, created_at: row.created_at, read: true, analysis_id: row.analysis_id })
})

app.post('/api/feedback', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const rating = Number(req.body?.rating)
  if (!Number.isInteger(rating) || rating < 1 || rating > 5) return res.status(422).json({ detail: 'Choose a rating from 1 to 5.' })
  const rec: GenericRecord = {
    id: uid(), owner_id: user.id, kind: 'feedback', analysis_id: null, unique_key: null,
    data: { rating, comment: String(req.body?.comment || '').slice(0, 500) }, created_at: now(),
  }
  db.records.set(rec.id, rec)
  res.json({ ok: true })
})

// --- India guidance ---
app.get('/api/india', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const p = indiaPrefs(user)
  res.json({ preferences: p, views: VIEWS, packages: PACKAGES, rules: guide(p), history: indiaHistory(user), review_enabled: true })
})

app.put('/api/india', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const b = req.body ?? {}
  if (b.date !== undefined && !calendarDate(b.date)) return res.status(422).json({ detail: 'Choose a valid calendar date.' })
  if (b.perspective !== undefined && !VIEWS.includes(b.perspective)) return res.status(422).json({ detail: 'Select a listed perspective.' })
  if (b.package !== undefined && !PACKAGES.includes(b.package)) return res.status(422).json({ detail: 'Select a listed package type.' })
  if (b.region && !REGIONS.includes(b.region)) return res.status(422).json({ detail: 'Select a listed state or UT.' })
  const patch: Record<string, unknown> = {}
  for (const k of ['perspective', 'package', 'online', 'category', 'origin', 'region', 'date', 'exception']) {
    if (b[k] !== undefined && b[k] !== null) patch[k] = b[k]
  }
  setIndiaPrefs(user, patch)
  const p = indiaPrefs(user)
  res.json({ preferences: p, views: VIEWS, packages: PACKAGES, rules: guide(p), history: indiaHistory(user), review_enabled: true })
})

app.post('/api/india/notes', (req, res) => {
  const user = requireUser(req, res, ['maintainer'])
  if (!user) return
  const b = req.body ?? {}
  const action = b.action ?? 'add'
  const target = b.target && indiaHistory().find(n => n.id === b.target)
  if (!['add', 'replace', 'withdraw'].includes(action) || (action === 'add' && b.target))
    return res.status(422).json({ detail: 'Choose a valid amendment action.' })
  if (action !== 'add') {
    if (!target || target.retired_from) return res.status(409).json({ detail: 'Select an active accepted note.' })
    if (b.start < target.start || (target.end && b.start > target.end) || (action === 'withdraw' && b.end))
      return res.status(422).json({ detail: 'Choose a date within the target period and leave the end blank for withdrawals.' })
    b.rule = target.rule
    b.region = target.region
  }
  const definition = guide({}).find(rule => rule.id === b.rule)
  if (!definition || !calendarDate(b.start) || (b.end != null && (!calendarDate(b.end) || b.end < b.start)) ||
      typeof b.text !== 'string' || b.text.length > 600 || typeof b.citation !== 'string' || b.citation.length > 260 ||
      String(b.citation || '').trim().length < 5 || String(b.text || '').trim().length < 12) {
    return res.status(422).json({ detail: 'Check the reference, scope and effective dates.' })
  }
  if (b.region && !REGIONS.includes(b.region)) return res.status(422).json({ detail: 'Select a listed state or UT.' })
  const rec: GenericRecord = {
    id: uid(), owner_id: user.id, kind: 'india_notice', analysis_id: null, unique_key: null, created_at: now(),
    data: { action, target: target?.id, target_version: target?.version, rule: b.rule, source: definition.url, clause: definition.clause,
      version: 1 + indiaHistory(user).filter(n => n.rule === b.rule).length, citation: String(b.citation).trim(), text: String(b.text).trim(), region: b.region || '', start: b.start, end: b.end || null, administrator: user.name },
  }
  db.records.set(rec.id, rec)
  audit(user.id, 'india.note', rec.id)
  const p = indiaPrefs(user)
  res.status(201).json({ preferences: p, views: VIEWS, packages: PACKAGES, rules: guide(p), history: indiaHistory(user), review_enabled: true })
})

app.post('/api/india/notes/:id/review', (req, res) => {
  const user = requireUser(req, res, ['maintainer'])
  if (!user) return
  const note = db.records.get(req.params.id)
  if (!note || note.kind !== 'india_notice' || !note.data.version) return res.status(404).json({ detail: 'Draft unavailable.' })
  if (note.owner_id === user.id) return res.status(403).json({ detail: 'A different administrator must review this draft.' })
  const { state, reason } = req.body ?? {}
  if (!['accepted', 'rejected'].includes(state) || typeof reason !== 'string' || !reason.trim() || reason.length > 600)
    return res.status(422).json({ detail: 'Choose a decision and explain it.' })
  if (state === 'accepted' && note.data.target &&
      !indiaHistory().some(n => n.id === note.data.target && !n.retired_from))
    return res.status(409).json({ detail: 'Another decision already retired this note. Reject the stale draft.' })
  const decision = addUniqueRecord(user.id, 'india_review', 'india-review:' + note.id,
    { note_id: note.id, state, reason: reason.trim(), reviewer: user.name })
  if (!decision) return res.status(409).json({ detail: 'Already reviewed. Refresh to see the decision.' })
  audit(user.id, 'india.review.' + state, note.id)
  if (state === 'accepted') for (const u of db.users.values()) notify(u.id, 'rules', 'Updated draft guidance for ' + note.data.rule, note.id)
  const p = indiaPrefs(user)
  res.json({ preferences: p, views: VIEWS, packages: PACKAGES, rules: guide(p), history: indiaHistory(user), review_enabled: true })
})

// --- Analyses ---
app.post('/api/sample', async (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  try {
    const key = req.body?.request_id ? 'sample:'+user.id+':'+String(req.body.request_id).slice(0,100) : ''
    const saved = key && db.records.get(db.uniqueRecords.get(key)||'')
    if (saved) return res.json(detail(db.analyses.get(saved.analysis_id!)!))
    const a = createAnalysis(user, 'Classic salted potato chips', { category: 'Food', origin: 'domestic' })
    try {
      for (const p of ['front','back']) {
        const file = path.resolve('samples',p+'.png')
        attachImage(a,fs.readFileSync(file),p+'.png',p.charAt(0).toUpperCase()+p.slice(1))
      }
    } catch(error) {
      for(const image of analysisImages(a.id)) removeImage(image.id)
      db.analyses.delete(a.id)
      throw error
    }
    if (key) addUniqueRecord(user.id,'sample_request',key,{},a.id)
    await processAnalysis(a)
    res.json(detail(a))
  } catch (err) {
    sendErr(res, err)
  }
})

function createDraft(req:Request,res:Response,user:User,name:string,context:Record<string,unknown>,parent?:string) {
  const requestId=req.body?.request_id
  if (requestId!==undefined && (typeof requestId!=='string'|| !/^[a-zA-Z0-9_-]{1,100}$/.test(requestId)))
    return res.status(422).json({detail:'Invalid request identifier.'})
  const key='draft:'+user.id+':'+requestId
  const fingerprint=digest(JSON.stringify([name,context,parent]))
  if (requestId) {
    const previous=db.records.get(db.uniqueRecords.get(key) || '')
    if (previous) {
      if (previous.data.fingerprint!==fingerprint) return res.status(409).json({detail:'Details changed. Reopen the saved scan from the workspace.'})
      return res.json(detail(db.analyses.get(previous.analysis_id!)!))
    }
  }
  const a=createAnalysis(user,name,context)
  a.parent_id=parent || null
  if(requestId) addUniqueRecord(user.id,'draft_request',key,{fingerprint},a.id)
  res.json(detail(a))
}

app.post('/api/analyses', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const ctx = (req.body?.context ?? {}) as Record<string, unknown>
  if (ctx.date !== undefined && !calendarDate(ctx.date)) return res.status(422).json({ detail: 'Choose a valid analysis date.' })
  if (ctx.region && !REGIONS.includes(String(ctx.region))) return res.status(422).json({ detail: 'Select a listed region or leave blank.' })
  if (typeof ctx.online === 'string') ctx.online = ctx.online === 'true'
  createDraft(req,res,user,String(req.body?.name ?? ''),ctx)
})

app.get('/api/analyses', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const q = String(req.query.q ?? '').toLowerCase()
  const status = String(req.query.status ?? '')
  const review = req.query.review === 'true' ? true : req.query.review === 'false' ? false : null
  const page = Math.max(1, Number(req.query.page || 1))
  const limit = Math.min(100, Math.max(1, Number(req.query.limit || 20)))
  let rows = scopedAnalyses(user).filter((a) => ['standard', 'revision'].includes(a.kind))
  if (q) rows = rows.filter((a) => a.name.toLowerCase().includes(q) || a.id.includes(q))
  if (status) rows = rows.filter((a) => a.status === status)
  if (review !== null) rows = rows.filter((a) => a.needs_review === review)
  rows.sort((a, b) => b.created_at.localeCompare(a.created_at))
  res.json({ total: rows.length, items: rows.slice((page - 1) * limit, page * limit).map(summary) })
})

app.get('/api/analyses/:id', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id)
  if (!a) return res.status(404).json({ detail: 'Record unavailable.' })
  res.json(detail(a))
})

app.post('/api/analyses/:id/images', upload.single('file'), (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id, true)
  if (!a || a.owner_id !== user.id || a.status !== 'draft') return res.status(409).json({ detail: 'Only your unsubmitted draft can be changed.' })
  if (!req.file) return res.status(422).json({ detail: 'Choose an image file.' })
  try {
    const crop = req.body?.crop ? JSON.parse(String(req.body.crop)) : null
    if (crop !== null && !Array.isArray(crop)) return res.status(422).json({ detail: 'Select a rectangular crop or clear the crop.' })
    const requestId=String(req.body.request_id||'').slice(0,100)
    const requestDigest=crypto.createHash('sha256').update(req.file.buffer).update(JSON.stringify([req.body.panel,req.body.rotation,crop])).digest('hex')
    const previous=requestId && analysisImages(a.id).find(i=>i.requestId===requestId)
    if (previous && previous.requestDigest!==requestDigest) return res.status(409).json({detail:'Upload changed. Reopen the saved draft before retrying.'})
    if (previous) return res.json(imageData(previous))
    const img = attachImage(a, req.file.buffer, req.file.originalname, String(req.body?.panel || 'Other'), Number(req.body?.rotation || 0), crop)
    img.requestId=requestId
    img.requestDigest=requestDigest
    res.json(imageData(img))
  } catch (err) {
    sendErr(res, err)
  }
})

app.delete('/api/analyses/:aid/images/:iid', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.aid, true)
  if (!a || a.owner_id !== user.id || a.status !== 'draft') return res.status(409).json({ detail: 'Only your unsubmitted draft can be changed.' })
  const img = db.images.get(req.params.iid)
  if (!img || img.analysis_id !== a.id) return res.status(404).json({ detail: 'Image unavailable.' })
  removeImage(img.id)
  audit(user.id,'image.delete',img.id)
  res.json({ removed: true })
})

app.get('/api/images/:iid', (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const img = db.images.get(req.params.iid)
  if (!img) return res.status(404).json({ detail: 'Record unavailable.' })
  if (!accessibleAnalysis(user, img.analysis_id)) return res.status(404).json({ detail: 'Record unavailable.' })
  const blob = db.blobs.get(img.storage_key)
  if (!blob) return res.status(404).json({ detail: 'Image unavailable.' })
  res.setHeader('Content-Type', img.media_type)
  res.send(blob)
})

app.post('/api/analyses/:id/submit', async (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id, true)
  if (!a) return res.status(404).json({ detail: 'Record unavailable.' })
  if (a.owner_id !== user.id) return res.status(403).json({ detail: 'Only the owner may submit.' })
  try {
    if (a.status === 'draft') await processAnalysis(a)
    res.json(detail(a))
  } catch (err) {
    sendErr(res, err)
  }
})

app.post('/api/analyses/:id/retry', async (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id)
  if (!a) return res.status(404).json({ detail: 'Record unavailable.' })
  if (a.owner_id !== user.id) return res.status(403).json({ detail: 'Only the owner can retry.' })
  if ((a.attempts ?? 0) >= 3) return res.status(409).json({ detail: 'Retry limit reached. Start a rescan.' })
  if (a.status !== 'failed') return res.status(409).json({ detail: 'Only failed analyses can be retried.' })
  try {
    await processAnalysis(a)
    res.json(detail(a))
  } catch (err) {
    sendErr(res, err)
  }
})

app.post('/api/analyses/:id/rescan', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const parent = accessibleAnalysis(user, req.params.id, true)
  if (!parent) return res.status(404).json({ detail: 'Record unavailable.' })
  createDraft(req,res,user,parent.name,structuredClone(parent.context),parent.id)
})

app.get('/api/analyses/:id/report.:ext', async (req, res) => {
  const user = requireUser(req, res)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id)
  if (!a) return res.status(404).json({ detail: 'Record unavailable.' })
  if (a.status!=='completed' || !a.snapshot) return res.status(409).json({ detail: 'Only completed reports can be exported.' })
  const ext = req.params.ext
  if (!['pdf','json'].includes(ext)) return res.status(404).json({ detail: 'Unsupported format.' })
  res.setHeader('Content-Disposition', `attachment; filename="LabelSure-${a.id}.${ext}"`)
  function exported() {
    res.locals.exported = true
    audit(user!.id,'export.'+ext,a!.id)
  }
  if (ext === 'json') { exported(); return res.json(a.snapshot) }
  if (ext === 'pdf') {
    let pdf: Buffer
    try {
      const images: Record<string, string> = {}
      for (const panel of a.snapshot.images as { id: string }[]) {
        const image = db.images.get(panel.id)
        if (!image || db.analyses.get(image.analysis_id)?.owner_id !== a.owner_id) throw new Error('Missing saved evidence')
        const blob = db.blobs.get(image.storage_key)
        if (blob) images[image.id] = blob.toString('base64')
      }
      pdf = await renderReportPdf(a.snapshot, images)
    } catch {
      res.removeHeader('Content-Disposition')
      return res.status(503).json({ detail: 'PDF export unavailable. Your saved report is intact. Retry or ask the operator to check Python and Noto fonts.' })
    }
    exported()
    res.setHeader('Content-Type', 'application/pdf')
    return res.send(pdf)
  }
  res.status(404).json({ detail: 'Unsupported format.' })
})

// --- Review & inspectors ---
app.get('/api/inspectors', (req, res) => {
  if (!requireUser(req, res, SCAN_ROLES)) return
  res.json(Array.from(db.users.values()).filter((u) => u.role === 'inspector' && u.active).map((u) => ({ id: u.id, name: u.name })))
})

app.post('/api/analyses/:id/assign', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id, true)
  if (!a || a.status !== 'completed' || !a.snapshot) return res.status(409).json({ detail: 'Finish processing before starting review.' })
  if (a.owner_id !== user.id) return res.status(403).json({ detail: 'Only the owner can assign this case.' })
  if (a.snapshot.revision) return res.status(409).json({ detail: 'Change the assignment on the source analysis.' })
  const targetId = String(req.body?.inspector_id || '') || null
  const target = targetId ? db.users.get(targetId) : null
  if (targetId && (!target || target.role !== 'inspector' || !target.active)) return res.status(422).json({ detail: 'Select an active inspector.' })
  a.assigned_id = targetId
  const family = new Set([a.id])
  for (const id of family) for (const child of db.analyses.values()) {
    if (child.parent_id===id && child.owner_id===user.id && child.snapshot?.revision) {
      child.assigned_id=targetId
      family.add(child.id)
    }
  }
  audit(user.id, `assign:${targetId ?? 'none'}`, a.id)
  if (target) notify(target.id, 'assignment', 'A label inspection was assigned to you.', uid(), a.id)
  res.json(detail(a))
})

function validateCorrection(body: Record<string, unknown>, snapshot: Record<string, unknown>): FieldItem | null {
  const key = String(body.field_key ?? '').trim()
  const val = String(body.value ?? '').trim()
  const unit = String(body.unit ?? '').trim()
  const regionIds = Array.isArray(body.region_ids) ? (body.region_ids as string[]) : []
  const regions = (snapshot.regions as RegionItem[]) ?? []
  const idx = new Map(regions.map((r) => [r.id, r]))
  if (new Set(regionIds).size !== regionIds.length || regionIds.some((id) => !idx.has(id))) {
    throw { status: 422, message: 'Select evidence from this report.' }
  }
  if (!key && !val && !unit) return null
  if (['manufacture_date','packing_date','import_date','use_by','best_before'].includes(key) && !calendarDate(val))
    throw { status: 422, message: 'Use an unambiguous calendar date (YYYY-MM-DD).' }
  if (!Object.hasOwn(LABELS,key) || !val || val.length > 200 || !regionIds.length) throw { status: 422, message: 'Choose a supported field, a corrected value and its evidence.' }
  if (key === 'net_quantity' || key === 'mrp') {
    const allowed = key === 'mrp' ? new Set(['INR']) : UNITS
    if (!allowed.has(unit) || !/^-?[0-9]{1,18}(?:\.[0-9]{1,9})?$/.test(val)) {
      throw { status: 422, message: 'Use a decimal value and the unit printed on the label.' }
    }
  }
  return {
    key,
    label: LABELS[key],
    value: val,
    unit,
    raw: regionIds.map((r) => idx.get(r)!.text).join('\n'),
    region_ids: regionIds,
    confidence: null,
    issue: '',
    source: 'reviewer',
  }
}

app.post('/api/analyses/:id/flags', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id, true)
  if (!a || a.status !== 'completed' || !a.snapshot) return res.status(409).json({ detail: 'Finish processing before starting review.' })
  const note = String(req.body?.note ?? '').trim()
  if (!note) return res.status(422).json({ detail: 'Enter a note.' })
  try {
    validateCorrection(req.body, a.snapshot)
  } catch (err) {
    return sendErr(res, err)
  }
  const flag: FlagRow = {
    id: uid(),
    analysis_id: a.id,
    actor_id: user.id,
    created_at: now(),
    status: 'open',
    reviewer_id: null,
    decided_at: null,
    revision_id: null,
    data: {
      note,
      field_key: String(req.body?.field_key ?? '').trim(),
      value: String(req.body?.value ?? '').trim(),
      unit: String(req.body?.unit ?? '').trim(),
      region_ids: Array.isArray(req.body?.region_ids) ? req.body.region_ids : [],
      actor: user.name,
      decision: '',
    },
  }
  db.flags.set(flag.id, flag)
  a.needs_review = true
  a.updated_at = now()
  audit(user.id, 'review.open', flag.id)
  for (const person of new Set([a.owner_id, a.assigned_id].filter((x): x is string => !!x && x !== user.id))) {
    notify(person, 'review', 'A new review flag needs attention.', flag.id, a.id)
  }
  res.json(detail(a))
})

app.post('/api/analyses/:aid/flags/:fid/decide', (req, res) => {
  const user = requireUser(req, res, ['inspector'])
  if (!user) return
  const a = accessibleAnalysis(user, req.params.aid, true)
  if (!a || a.status !== 'completed' || !a.snapshot) return res.status(409).json({ detail: 'Finish processing before starting review.' })
  const flag = db.flags.get(req.params.fid)
  if (!flag || flag.analysis_id !== a.id) return res.status(404).json({ detail: 'Flag unavailable.' })
  if (flag.status !== 'open') return res.status(409).json({ detail: 'A decision has already been recorded.' })
  const decision = String(req.body?.decision ?? '')
  const reason = String(req.body?.reason ?? '').trim()
  if (!['accept', 'reject', 'resolve', 'confirm', 'dismiss'].includes(decision) || !reason || reason.length > 1000) return res.status(422).json({ detail: 'Select a valid decision and enter a reason.' })
  const isProposal = Boolean(flag.data.field_key)
  if (isProposal !== ['accept','reject'].includes(decision)) return res.status(422).json({ detail: 'Accept or reject a proposed correction. Resolve a note.' })
  if (decision === 'accept') {
    const snap = structuredClone(a.snapshot) as Record<string, unknown>
    const after = validateCorrection(flag.data, snap)!
    const origFields = snap.fields as FieldItem[]
    const before = origFields.filter((f) => f.key === after.key)
    const nextFields = [...origFields.filter((f) => f.key !== after.key), after]
    const outcome = evaluate(snap.pack as Pack, nextFields, snap.context as Record<string, unknown>, snap.regions as RegionItem[])
    const revId = uid()
    let source = a
    while (source.kind==='revision' && source.parent_id && db.analyses.has(source.parent_id))
      source=db.analyses.get(source.parent_id)!
    const readings=(source.snapshot!.fields as FieldItem[]).filter(f=>f.key===after.key)
    const original = readings.length===1 ? readings[0].value : readings.length ? readings.map(f=>f.value) : null
    const timestamp = now()
    const rev: AnalysisRow = {
      id: revId,
      owner_id: a.owner_id,
      assigned_id: a.assigned_id,
      kind: 'revision',
      name: a.name,
      context: structuredClone(a.context),
      created_at: now(),
      updated_at: now(),
      status: 'completed',
      stage: 'Report ready',
      error: '',
      version: a.version,
      outcome: outcome.outcome,
      needs_review: outcome.needs_review,
      parent_id: a.id,
      snapshot: {
        ...snap,
        ...outcome,
        id: revId,
        parent_id: a.id,
        created_at: now(),
        completed_at: now(),
        fields: nextFields,
        revision: { field_key: after.key, before, after, original_ocr_value: original,
          override_value: after.value, timestamp, actor_id: user.id, rule_set_version: a.version, actor: user.name, reason, proposal: flag.data.note, proposed_by: flag.data.actor, flag_id: flag.id },
        india: guide(a.context, nextFields),
      },
    }
    db.analyses.set(rev.id, rev)
    audit(user.id, 'review.override', rev.id)
    flag.revision_id = rev.id
  }
  flag.status = decision === 'accept' ? 'accepted' : decision === 'reject' ? 'rejected' : decision === 'confirm' ? 'confirmed' : decision === 'dismiss' ? 'dismissed' : 'resolved'
  flag.data = { ...flag.data, decision: reason, reviewer: user.name }
  flag.reviewer_id = user.id
  flag.decided_at = now()
  a.updated_at = now()
  const hasOpen = Array.from(db.flags.values()).some((f) => f.analysis_id === a.id && f.status === 'open')
  a.needs_review = Boolean(hasOpen || (a.snapshot.needs_review && !flag.revision_id))
  audit(user.id, `review.${flag.status}`, flag.id)
  for (const person of new Set([a.owner_id, a.assigned_id].filter((x): x is string => !!x && x !== user.id))) {
    notify(person, 'review', `Review flag ${flag.status}.`, `decision-${flag.id}`, a.id)
  }
  res.json(detail(a))
})

// --- Rule Library ---
app.get('/api/rules', (req, res) => {
  if (!requireUser(req, res, ['maintainer'])) return
  res.json(Array.from(db.ruleSets.values()).sort((a, b) => b.version - a.version).map(versionDto))
})

app.post('/api/rules', (req, res) => {
  const user = requireUser(req, res, ['maintainer'])
  if (!user) return
  if (Array.from(db.ruleSets.values()).some((r) => r.state === 'draft')) return res.status(409).json({ detail: 'A draft already exists. Resume editing it.' })
  const active = activeRuleSet()
  const nextVersion = Math.max(0, ...Array.from(db.ruleSets.keys())) + 1
  if (!active) return res.status(409).json({detail:'No published version to copy.'})
  const pack: Pack = { ...structuredClone(active.pack), version: nextVersion }
  const row: RuleSetRow = {
    version: nextVersion, created_at: now(), state: 'draft', pack,
    reviewer: '', reviewer_id: null, reviewer_note: '', published_at: '',
  }
  db.ruleSets.set(nextVersion, row)
  audit(user.id, 'rules.create', String(nextVersion))
  res.json(versionDto(row))
})

app.post('/api/rules/:version/validate', (req, res) => {
  if (!requireUser(req, res, ['maintainer'])) return
  const v = Number(req.params.version)
  if (!db.ruleSets.has(v)) return res.status(404).json({ detail: 'Version unavailable.' })
  const result = validatePack(req.body?.pack, v)
  res.json({ valid: result.valid, errors: result.errors, fixtures: result.fixtures })
})

app.put('/api/rules/:version', (req, res) => {
  const user = requireUser(req, res, ['maintainer'])
  if (!user) return
  const v = Number(req.params.version)
  const row = db.ruleSets.get(v)
  if (!row) return res.status(404).json({ detail: 'Version unavailable.' })
  if (row.state !== 'draft') return res.status(409).json({ detail: 'Published versions are immutable. Create a draft.' })
  if (req.body?.expected_digest !== packDigest(row.pack)) {
    return res.status(409).json({ detail: 'The draft has changed. Reload it and review the differences.' })
  }
  const result = validatePack(req.body?.pack, v)
  if (!result.valid || !result.pack) return res.status(422).json({ detail: result.errors.join(' ') })
  row.pack = result.pack
  audit(user.id, 'rules.save', String(v))
  res.json(versionDto(row))
})

app.post('/api/rules/:version/publish', (req, res) => {
  const user = requireUser(req, res, ['maintainer'])
  if (!user) return
  const v = Number(req.params.version)
  const row = db.ruleSets.get(v)
  if (!row) return res.status(404).json({ detail: 'Version unavailable.' })
  if (row.state !== 'draft') return res.status(409).json({ detail: 'Published versions are immutable. Create a draft.' })
  const note = typeof req.body?.reviewer_note === 'string' ? req.body.reviewer_note.trim() : ''
  if (!note || note.length > 1000) return res.status(422).json({detail:'Enter a reviewer note of up to 1000 characters.'})
  if (req.body?.expected_digest !== packDigest(row.pack)) return res.status(409).json({detail:'Draft changed. Reload and review before publishing.'})
  const result = validatePack(row.pack, v)
  if (!result.valid || !result.fixtures.length) return res.status(422).json({ detail: 'Run and pass all required fixtures first.' })
  const prev = activeRuleSet()
  if (prev) prev.state = 'archived'
  row.state = 'published'
  row.reviewer_id = user.id
  row.reviewer = user.name
  row.reviewer_note = note
  row.published_at = now()
  audit(user.id, 'rules.publish', String(v))
  for (const u of db.users.values()) {
    if (u.active && u.role !== 'consumer') notify(u.id, 'rules', `Demo rules v${v} now apply to new submissions.`, String(v))
  }
  res.json(versionDto(row))
})

// --- Batches ---
app.post('/api/batches/validate', upload.single('manifest'), (req, res) => {
  if (!requireUser(req, res, SCAN_ROLES)) return
  if (!req.file) return res.status(422).json({ detail: 'Upload a CSV manifest.' })
  const rawPaths = req.body?.paths
  const paths = Array.isArray(rawPaths) ? rawPaths.map(String) : rawPaths ? [String(rawPaths)] : []
  try {
    res.json({ rows: parseManifest(req.file.buffer, paths) })
  } catch (err) {
    sendErr(res, err)
  }
})

app.post('/api/batches', upload.fields([{ name: 'manifest', maxCount: 1 }, { name: 'images', maxCount: 100 }]), async (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const files = req.files as Record<string, Express.Multer.File[]> | undefined
  const manifest = files?.manifest?.[0]
  const images = files?.images ?? []
  if (!manifest) return res.status(422).json({ detail: 'Upload a CSV manifest.' })
  const rawPaths = req.body?.paths
  const paths = Array.isArray(rawPaths) ? rawPaths.map(String) : rawPaths ? [String(rawPaths)] : []
  try {
    if (images.length !== paths.length) return res.status(422).json({ detail: 'Supply one path per uploaded image.' })
    const rows = parseManifest(manifest.buffer, paths)
    const batchId = uid()
    const batchRec: GenericRecord = { id: batchId, owner_id: user.id, kind: 'op_batch', analysis_id: null, unique_key: null, created_at: now(), data: { rows: [] } }
    db.records.set(batchId, batchRec)
    const children: Array<Record<string, unknown>> = []
    for (const r of rows) {
      const entry: Record<string, unknown> = { product_key: r.product_key, name: r.name, error: r.error, id: null }
      if (!r.error) {
        try {
          const a = createAnalysis(user, r.name, { category: r.category, origin: r.origin, batch_id: batchId })
          attachPanels(a,r.indices.map(i=>images[i]))
          await processAnalysis(a)
          entry.id = a.id
        } catch {
          entry.error = 'Check uploaded images and retry.'
        }
      }
      children.push(entry)
      batchRec.data.rows = children
      if (!remote) await persist()
    }
    batchRec.data.rows = children
    audit(user.id, 'batch.create', batchId)
    res.json(batchInfo(batchRec))
  } catch (err) {
    sendErr(res, err)
  }
})

app.get('/api/batches', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const page = Math.max(1, Number(req.query.page || 1))
  const list = Array.from(db.records.values())
    .filter((r) => r.owner_id === user.id && r.kind === 'op_batch')
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
  const slice = list.slice((page - 1) * 8, page * 8 + 1)
  res.json({
    items: slice.slice(0, 8).map((b) => ({ id: b.id, created_at: b.created_at, total: ((b.data.rows as unknown[]) ?? []).length })),
    has_more: slice.length > 8,
  })
})

app.get('/api/batches/:id', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const b = db.records.get(req.params.id)
  if (!b || b.owner_id !== user.id || b.kind !== 'op_batch') return res.status(404).json({ detail: 'Record unavailable.' })
  res.json(batchInfo(b, Math.max(1, Number(req.query.page || 1))))
})

app.post('/api/batches/:bid/rows/:aid/:action', async (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const b = db.records.get(req.params.bid)
  const a = db.analyses.get(req.params.aid)
  if (!b || b.owner_id !== user.id || !a || a.owner_id !== user.id) return res.status(404).json({ detail: 'Batch row unavailable.' })
  if (b.kind !== 'op_batch' || a.context.batch_id !== b.id || !(b.data.rows as {id:string}[]).some(row => row.id === a.id))
    return res.status(404).json({ detail: 'Batch row unavailable.' })
  if (!['cancel','retry'].includes(req.params.action)) return res.status(422).json({ detail: 'Choose retry or cancel.' })
  if (req.params.action === 'cancel') {
    if (a.status !== 'queued') return res.status(409).json({ detail: 'Only queued rows can be cancelled.' })
    a.status = 'cancelled'
  } else {
    if ((a.attempts ?? 0) >= 3) return res.status(409).json({ detail: 'Retry limit reached. Start a rescan.' })
    if (a.status !== 'failed') return res.status(409).json({ detail: 'Only failed jobs can be retried.' })
    await processAnalysis(a)
  }
  res.json({ status: a.status })
})

app.get('/api/batches/:id/summary.csv', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const b = db.records.get(req.params.id)
  if (!b || b.owner_id !== user.id || b.kind !== 'op_batch') return res.status(404).json({ detail: 'Record unavailable.' })
  const rows = batchRows(b) as Array<Record<string, unknown>>
  const cols = ['product_key', 'name', 'id', 'status', 'outcome', 'version', 'needs_review', 'error']
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const csv = [[...cols, 'mode', 'scope'].map(esc).join(','), ...rows.map((r) => [...cols.map((c) => esc(r[c])), esc(WATERMARK), esc(DISCLAIMER)].join(','))].join('\n')
  res.setHeader('Content-Type', 'text/csv')
  res.setHeader('Content-Disposition', `attachment; filename="batch-${b.id}.csv"`)
  res.send('\uFEFF' + csv)
})

// --- Partner sandbox keys ---
function tokenDto(r: GenericRecord) {
  const today = now().slice(0, 10)
  return {
    id: r.id,
    created_at: r.created_at,
    label: r.data.label,
    scopes: r.data.scopes,
    expires: r.data.expires,
    revoked: r.data.revoked ?? null,
    daily_quota: PARTNER_QUOTA,
    used: r.data.day === today ? Number(r.data.used ?? 0) : 0,
  }
}

app.get('/api/partner-keys', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const items = Array.from(db.records.values())
    .filter((r) => r.kind === 'op_token' && r.owner_id === user.id)
    .sort((a, b) => b.created_at.localeCompare(a.created_at))
    .map(tokenDto)
  res.json(items)
})

app.post('/api/partner-keys', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const label = String(req.body?.label ?? '').trim()
  const scopes = Array.isArray(req.body?.scopes) ? req.body.scopes.filter((s: string) => ['submit', 'status', 'report', 'prelisting'].includes(s)) : []
  if (!label || !scopes.length) return res.status(422).json({ detail: 'Enter a label and choose at least one scope.' })
  const tokenId = uid()
  const token = `ls_${tokenId}.${crypto.randomBytes(24).toString('base64url')}`
  const expires = new Date(Date.now() + 30 * 86400 * 1000).toISOString().slice(0, 10)
  const rec: GenericRecord = {
    id: tokenId, owner_id: user.id, kind: 'op_token', analysis_id: null, unique_key: null, created_at: now(),
    data: { label, scopes: Array.from(new Set(scopes)).sort(), digest: digest(token), expires, used: 0 },
  }
  db.records.set(tokenId, rec)
  audit(user.id, 'partner.issue', tokenId)
  res.json({ ...tokenDto(rec), token })
})

app.delete('/api/partner-keys/:id', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const rec = db.records.get(req.params.id)
  if (!rec || rec.owner_id !== user.id || rec.kind !== 'op_token') return res.status(404).json({ detail: 'Record unavailable.' })
  rec.data = { ...rec.data, revoked: now() }
  res.json(tokenDto(rec))
})

app.post('/api/v1/:mode', upload.array('images', 6), async (req, res) => {
  const scope = req.params.mode === 'prelisting' ? 'prelisting' : 'submit'
  const auth = String(req.headers.authorization || '')
  const m = auth.match(/^Bearer (ls_([A-Za-z0-9_-]+)\.[A-Za-z0-9_-]+)$/i)
  if (!m) return res.status(401).json({ detail: 'A valid partner sandbox token is required.' })
  const rec = db.records.get(m[2])
  if (!rec || rec.kind !== 'op_token' || rec.data.revoked || digest(m[1]) !== rec.data.digest) {
    return res.status(401).json({ detail: 'A valid partner sandbox token is required.' })
  }
  if (!(rec.data.scopes as string[]).includes(scope)) return res.status(403).json({ detail: `Token lacks ${scope} scope.` })
  const user = db.users.get(rec.owner_id)
  if (!user || !enabled(user) || !SCAN_ROLES.includes(user.role) ||
      typeof rec.data.expires !== 'string' || rec.data.expires < now().slice(0,10))
    return res.status(403).json({ detail: 'Partner access denied.' })
  try {
    const listing = JSON.parse(String(req.body?.listing || '{}'))
    const a = createAnalysis(user, String(listing.name || 'Partner submission'), {
      category: listing.category || 'Food', origin: listing.origin || 'unknown', source: 'partner sandbox',
    })
    const imgs = (req.files as Express.Multer.File[]) ?? []
    attachPanels(a,imgs)
    await processAnalysis(a)
    rec.data.day = now().slice(0, 10)
    rec.data.used = Number(rec.data.used ?? 0) + 1
    res.json({ id: a.id, status: a.status, mode: 'demo', environment: 'partner sandbox', error: a.error, type: scope, version: a.version, outcome: a.outcome, needs_review: a.needs_review, disclaimer: DISCLAIMER, watermark: WATERMARK, replayed: false })
  } catch (err) {
    sendErr(res, err)
  }
})

// --- Analytics ---
app.get('/api/analytics', (req, res) => {
  const user = requireUser(req, res, ['manufacturer', 'msme', 'inspector', 'maintainer'])
  if (!user) return
  const aggregateOnly = user.role === 'maintainer'
  const category = String(req.query.category ?? '')
  const region = String(req.query.region ?? '')
  const state = String(req.query.state ?? 'all')
  const rule = String(req.query.rule ?? '')
  const version = req.query.version ? Number(req.query.version) : null
  const page = Math.max(1, Number(req.query.page || 1))
  const start = String(req.query.start || ''), end = String(req.query.end || '')
  if ((start && !calendarDate(start)) || (end && !calendarDate(end)) || (start && end && start > end) ||
      !['all','pending','clear','revised'].includes(state) || !Number.isSafeInteger(page) ||
      (version !== null && (!Number.isSafeInteger(version) || version < 1)))
    return res.status(422).json({ detail: 'Check analytics dates, state, version and page.' })
  const list = (aggregateOnly ? Array.from(db.analyses.values()) : scopedAnalyses(user)).filter(
    (a) => ['standard', 'revision'].includes(a.kind) && a.status === 'completed' && a.snapshot,
  )
  const total: Record<string, number> = {}
  const byArea = new Map<string, Record<string, number>>()
  const byRule = new Map<string, Record<string, number>>()
  const byDay = new Map<string, Record<string, number>>()
  const titles = new Map<string, string>()
  const categories = new Set<string>()
  const versions = new Set<number>()
  const items: Array<Record<string, unknown>> = []
  for (const a of list) {
    const snap = a.snapshot!
    const date = a.created_at.slice(0, 10)
    if ((start && date < start) || (end && date > end)) continue
    const cat = String(a.context.category ?? '')
    const area = String(a.context.region ?? '')
    if (cat) categories.add(cat)
    if (a.version) versions.add(a.version)
    if (category && category !== cat) continue
    if (region && region !== area) continue
    if (version !== null && version !== a.version) continue
    if (state === 'pending' && !a.needs_review) continue
    if (state === 'clear' && a.needs_review) continue
    if (state === 'revised' && !snap.revision) continue
    const checks = (snap.checks as Array<Record<string, unknown>>) ?? []
    if (rule && !checks.some((c) => c.id === rule && c.outcome === 'Fail')) continue
    const inc = (m: Record<string, number>, k: string, v = 1) => { m[k] = (m[k] ?? 0) + v }
    const unresolved = checks.some((c) => c.outcome === 'Unverified')
    const stats = { total: 1, pending: a.needs_review ? 1 : 0, uncertain: unresolved ? 1 : 0, suspected: a.outcome === 'Fail' ? 1 : 0, reviewed: 0 }
    for (const [k, v] of Object.entries(stats)) inc(total, k, v)
    const day = a.created_at.slice(0, 10)
    const dObj = byDay.get(day) ?? {}
    for (const [k, v] of Object.entries(stats)) inc(dObj, k, v)
    byDay.set(day, dObj)
    if (REGIONS.includes(area)) {
      const aObj = byArea.get(area) ?? {}
      for (const [k, v] of Object.entries(stats)) inc(aObj, k, v)
      byArea.set(area, aObj)
    }
    for (const c of checks) {
      const id = String(c.id)
      titles.set(id, String(c.title))
      const rObj = byRule.get(id) ?? {}
      inc(rObj, 'total', 1)
      inc(rObj, String(c.outcome), 1)
      byRule.set(id, rObj)
    }
    if (!aggregateOnly && (page - 1) * 10 < total.total && total.total <= page * 10) {
      items.push({ id: a.id, name: a.name, date: day, outcome: a.outcome, pending: a.needs_review, version: a.version })
    }
  }
  const priv = aggregateOnly || Boolean(region)
  const suppressed = priv && (total.total ?? 0) < REGION_MIN_COUNT
  res.json({
    mode: 'demo',
    minimum: REGION_MIN_COUNT,
    suppressed,
    aggregate_only: aggregateOnly,
    categories: Array.from(categories).sort(),
    versions: Array.from(versions).sort((a, b) => a - b),
    items: suppressed ? [] : items,
    volume: suppressed ? {} : total,
    map: TILES.map(([code, name, x, y]) => {
      const c = byArea.get(name) ?? {}
      return (c.total ?? 0) >= REGION_MIN_COUNT ? { code, name, x, y, ...c } : { code, name, x, y }
    }),
    rules: suppressed ? [] : Array.from(byRule.entries()).map(([id, v]) => ({ id, title: titles.get(id), ...v })),
    trend: suppressed ? [] : Array.from(byDay.entries()).sort(([a], [b]) => a.localeCompare(b)).map(([date, v]) => ({ date, ...v })),
  })
})

// --- Nutrition & scale simulator ---
app.get('/api/nutrition/:id', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id)
  if (!a || !a.snapshot) return res.status(404).json({ detail: 'Inspection unavailable.' })
  const pack = a.snapshot.pack as Pack
  res.json({
    analysis_id: a.id, name: a.name, completed_at: a.snapshot.completed_at, mode: a.snapshot.mode,
    version: a.version, disclaimer: DISCLAIMER, watermark: WATERMARK,
    ...parseNutrition(a.snapshot.regions as RegionItem[], pack.threshold),
  })
})

app.get('/api/scale/:id', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id)
  if (!a || !a.snapshot) return res.status(404).json({ detail: 'Inspection unavailable.' })
  const readings = Array.from(db.records.values())
    .filter((r) => r.analysis_id === a.id && r.kind === 'simulation')
    .sort((x, y) => y.created_at.localeCompare(x.created_at))
    .map((r) => ({ id: r.id, ...r.data }))
  res.json({ analysis_id: a.id, name: a.name, completed_at: a.snapshot.completed_at, mode: a.snapshot.mode, version: a.version, disclaimer: DISCLAIMER, watermark: WATERMARK, readings })
})

app.post('/api/scale/:id', (req, res) => {
  const user = requireUser(req, res, SCAN_ROLES)
  if (!user) return
  const a = accessibleAnalysis(user, req.params.id)
  if (!a || !a.snapshot) return res.status(404).json({ detail: 'Inspection unavailable.' })
  const b = req.body ?? {}
  if (b.connected === false) return res.status(409).json({ detail: 'Simulator disconnected. Reconnect and retry. No reading was saved.' })
  const mass = (value: unknown) => ['string','number'].includes(typeof value) && /^\d+(?:\.\d{1,6})?$/.test(String(value)) && Number(value) <= 1000000
  if (b.connected !== true || !['g','kg'].includes(b.unit) || !mass(b.gross) || !mass(b.tare) ||
      (b.declared != null && (!mass(b.declared) || Number(b.declared) <= 0)) ||
      (b.calibrated_until != null && !calendarDate(b.calibrated_until)))
    return res.status(422).json({ detail: 'Check simulator connection, masses, unit and calibration date.' })
  const gross = Number(b.gross), tare = Number(b.tare)
  if (!Number.isFinite(gross) || gross <= 0 || !Number.isFinite(tare) || tare < 0 || tare > gross) {
    return res.status(422).json({ detail: 'Tare must be at most the gross mass.' })
  }
  const today = now().slice(0, 10)
  const calibration = b.calibrated_until ? (String(b.calibrated_until) >= today ? 'current' : 'expired') : 'unknown'
  const reason = calibration !== 'current'
    ? 'A current calibration is required.'
    : !b.declared
      ? 'Enter the declared mass for comparison.'
      : 'No reviewed maximum permissible error rule is configured.'
  const data = {
    instrument: String(b.instrument || 'Simulator'),
    calibrated_until: b.calibrated_until || null,
    connected: true,
    unit: b.unit === 'kg' ? 'kg' : 'g',
    gross: String(gross),
    tare: String(tare),
    declared: b.declared ? String(b.declared) : null,
    sampling: String(b.sampling || ''),
    mode: 'simulator',
    recorded_at: now(),
    calibration,
    net: String(Number((gross - tare).toFixed(6))),
    comparison: null,
    reason,
    rule_version: null,
  }
  const id = uid()
  db.records.set(id, { id, owner_id: user.id, kind: 'simulation', analysis_id: a.id, data, unique_key: null, created_at: now() })
  res.status(201).json({ id, ...data })
})

// --- Complaints ---
function complaintOfficer(region: string, escalation = false): User | undefined {
  const config = escalation ? process.env.COMPLAINT_ESCALATIONS : process.env.COMPLAINT_ROUTES
  let routes: Record<string, string>
  try { routes = JSON.parse(config ?? '{}') } catch { return undefined }
  if (!routes || typeof routes !== 'object' || Array.isArray(routes) ||
      Object.values(routes).some(v => typeof v !== 'string' || !v.trim())) return undefined
  const email = (routes[region] ?? routes['*'])?.trim().toLowerCase()
  if (!email && (escalation || Object.keys(routes).length)) return undefined
  return Array.from(db.users.values()).filter(u => u.active && u.role === 'inspector' &&
    (DEMO_ENABLED || !u.email.endsWith('@demo.invalid')) && (!email || u.email === email))
    .sort((a,b) => a.email.localeCompare(b.email))[0]
}
function complaintDto(r: GenericRecord, a: AnalysisRow, user: User) {
  const history = (r.data.history as Array<Record<string, unknown>>) ?? []
  const state = String(history[history.length - 1]?.status ?? 'Received')
  const options: string[] = []
  if (!['Resolved', 'Duplicate', 'Closed'].includes(state)) {
    if (['In review', 'Received'].includes(state)) {
      if (state === 'Received') options.push('In review')
      if (r.data.possible_duplicate) options.push('Duplicate')
    }
    options.push('Investigating')
    if (state !== 'Escalated') options.push('Escalated')
    if (['Investigating', 'Escalated'].includes(state)) options.push('Resolved')
    options.push('Closed')
  }
  return {
    id: r.id, analysis_id: a.id, created_at: r.created_at, processing: a.status,
    issue: r.data.issue, product: a.name, status: state, history, contact: r.data.contact,
    region: r.data.region, desk: r.data.desk ?? 'General review',
    next_steps: user.role === 'inspector' ? options : [],
    investigation: user.role === 'inspector' ? (r.data.investigation ?? []) : [],
    possible_duplicate: user.role === 'inspector' ? (r.data.possible_duplicate ?? null) : null,
  }
}

app.get('/api/complaints', (req, res) => {
  const user = requireUser(req, res, ['consumer', 'inspector'])
  if (!user) return
  const offset = Math.max(0, Number(req.query.offset || 0))
  const limit = Math.min(50, Math.max(1, Number(req.query.limit || 20)))
  const list = Array.from(db.records.values())
    .filter((r) => r.kind === 'complaint')
    .map((r) => ({ r, a: r.analysis_id ? db.analyses.get(r.analysis_id) : undefined }))
    .filter((x): x is { r: GenericRecord; a: AnalysisRow } =>
      Boolean(x.a && (user.role === 'consumer' ? x.r.owner_id === user.id : x.a.assigned_id === user.id)),
    )
    .sort((x, y) => y.r.created_at.localeCompare(x.r.created_at))
  const slice = list.slice(offset, offset + limit + 1)
  res.json({ items: slice.slice(0, limit).map((x) => complaintDto(x.r, x.a, user)), more: slice.length > limit })
})

app.get('/api/complaints/:id', (req, res) => {
  const user = requireUser(req, res, ['consumer', 'inspector'])
  if (!user) return
  const r = db.records.get(req.params.id)
  const a = r?.analysis_id ? db.analyses.get(r.analysis_id) : undefined
  if (!r || !a || r.kind !== 'complaint') return res.status(404).json({ detail: 'Receipt unavailable.' })
  if (user.role === 'consumer' ? r.owner_id !== user.id : a.assigned_id !== user.id) return res.status(404).json({ detail: 'Receipt unavailable.' })
  res.json(complaintDto(r, a, user))
})

app.post('/api/complaints', upload.array('images', 6), async (req, res) => {
  const user = requireUser(req, res, ['consumer'])
  if (!user) return
  const imgs = (req.files as Express.Multer.File[]) ?? []
  const product = String(req.body?.product ?? '').trim()
  const issue = String(req.body?.issue ?? '').trim()
  if (req.body?.demo !== 'true' && req.body?.demo !== true) return res.status(422).json({ detail: 'Select demonstration screening to submit this private receipt.' })
  if (!imgs.length || !product || !issue) return res.status(422).json({ detail: 'Enter the product and issue, and add one to six photos.' })
  const region = String(req.body?.region ?? '').trim()
  if (region && !REGIONS.includes(region)) return res.status(422).json({ detail: 'Choose a listed state or union territory.' })
  const consent = (value: unknown) => ['on', 'true', '1'].includes(String(value))
  if ((String(req.body.contact || '').trim() && !consent(req.body.contact_consent)) ||
      (region && !consent(req.body.location_consent))) {
    return res.status(422).json({ detail: 'Remove optional details or consent to sharing them with the assigned officer.' })
  }
  const package_type = String(req.body.package_type || 'Unknown')
  const category = String(req.body.category || 'Unknown')
  const origin = String(req.body.origin || 'unknown')
  const sales_channel = String(req.body.sales_channel || 'unknown')
  const claimed_exception = String(req.body.claimed_exception || '').trim()
  if (!PACKAGES.includes(package_type) || !['Food','Beverages','Personal care','Household','Cosmetics','Electronics','Other','Unknown'].includes(category) ||
      !['domestic','imported','unknown'].includes(origin) || !['online','offline','unknown'].includes(sales_channel) || claimed_exception.length > 120)
    return res.status(422).json({ detail: 'Check package type, category, origin, sales channel and exception.' })
  const context = { package_type, category, origin, sales_channel, claimed_exception, region,
    package: package_type, online: sales_channel === 'unknown' ? null : sales_channel === 'online',
    exception: claimed_exception, mode: 'demo' }
  const fingerprint = crypto.createHash('sha256').update(imgs.map(f => crypto.createHash('sha256').update(f.buffer).digest('hex')).sort().join(':')).digest('hex')
  const requestId = String(req.body?.request_id || uid()).slice(0, 128)
  const key = `complaint:${user.id}:${requestId}`
  const requestDigest = digest(JSON.stringify([fingerprint, product, issue, region, String(req.body?.contact || ''), context]))
  const previousId = db.uniqueRecords.get(key)
  const previous = previousId ? db.records.get(previousId) : undefined
  if (previous) {
    if (previous.data.request_digest !== requestDigest) return res.status(409).json({ detail: 'This submission key was used for different details. Start a new complaint.' })
    const saved = db.analyses.get(previous.analysis_id!)!
    return res.json(complaintDto(previous, saved, user))
  }
  const duplicate = Array.from(db.records.values()).find(r => r.kind === 'complaint' && r.owner_id === user.id && r.data.fingerprint === fingerprint)
  const officer = complaintOfficer(region)
  if (!officer) return res.status(503).json({ detail: 'No active inspector for this desk.' })
  try {
    const a = createAnalysis(user, product, context, 'complaint')
    a.assigned_id = officer.id
    attachPanels(a,imgs)
    const id = uid()
    const created = now()
    const rec: GenericRecord = {
      id, owner_id: user.id, kind: 'complaint', analysis_id: a.id, unique_key: key, created_at: created,
      data: {
        issue, contact_consent: consent(req.body.contact_consent), location_consent: consent(req.body.location_consent), contact: String(req.body?.contact ?? '').trim(), region,
        desk: region ? `${region} review` : 'General review',
        history: [{ status: 'Received', at: created, note: 'Assigned for private review.' }],
        investigation: [], possible_duplicate: duplicate?.id || null, fingerprint, request_digest: requestDigest,
      },
    }
    db.records.set(id, rec)
    db.uniqueRecords.set(key, id)
    await processAnalysis(a)
    notify(officer.id, 'assignment', 'A private complaint is ready for triage.', `complaint:${id}`, a.id)
    res.status(201).json(complaintDto(rec, a, user))
  } catch (err) {
    sendErr(res, err)
  }
})

app.post('/api/complaints/:id/triage', (req, res) => {
  const user = requireUser(req, res, ['inspector'])
  if (!user) return
  const r = db.records.get(req.params.id)
  const a = r?.analysis_id ? db.analyses.get(r.analysis_id) : undefined
  if (!r || !a || r.kind !== 'complaint' || a.assigned_id !== user.id) return res.status(404).json({ detail: 'Receipt unavailable.' })
  const history = (r.data.history as Array<Record<string, unknown>>) ?? []
  const note = String(req.body?.note ?? '').trim()
  const status = String(req.body?.status ?? '')
  if (Number(req.body?.revision) !== history.length) return res.status(409).json({ detail: 'This receipt has changed. Refresh before updating its status.' })
  if (!note || note.length > 2000 || !complaintDto(r, a, user).next_steps.includes(status)) return res.status(422).json({ detail: 'Choose an available status and enter a note (up to 2000 characters).' })
  if (['Investigating', 'Escalated', 'Resolved'].includes(status) && !String(req.body?.investigation || '').trim()) return res.status(422).json({ detail: 'Record the evidence examined, escalation reason or resolution details.' })
  const at = now()
  const supervisor = status === 'Escalated' ? complaintOfficer(String(r.data.region || ''), true) : undefined
  if (status === 'Escalated' && !supervisor && process.env.COMPLAINT_ESCALATIONS?.trim() &&
      process.env.COMPLAINT_ESCALATIONS.trim() !== '{}') {
    return res.status(503).json({ detail: 'Escalation desk unavailable. Ask the administrator to check the configured inspector.' })
  }
  const inv = [...((r.data.investigation as Array<Record<string, unknown>>) ?? [])]
  if (req.body?.investigation) inv.push({ status, at, note: String(req.body.investigation).trim() })
  r.data = { ...r.data, history: [...history, { status, at, note }], investigation: inv,
    ...(status === 'Escalated' ? { desk: 'Escalated · awaiting internal review' } : {}) }
  if (supervisor && supervisor.id !== user.id) {
    a.assigned_id = supervisor.id
    r.data.desk = 'Internal escalation review'
    r.data.possible_duplicate = null
    notify(supervisor.id, 'assignment', 'A complaint needs escalation review.', 'escalation:' + r.id, a.id)
    audit(user.id, 'complaint.transfer', r.id)
  }
  audit(user.id, 'complaint.triage', r.id)
  notify(r.owner_id, 'review', `Complaint status updated to ${status}.`, `triage:${r.id}:${history.length}`, a.id)
  if (a.assigned_id !== user.id) return res.json({ transferred: true })
  res.json(complaintDto(r, a, user))
})

// Multipart/parser failures must remain structured and must not expose internals.
app.use('/api',(_req,res)=>res.status(404).json({detail:'Not found.'}))
app.use((err: unknown, _req: Request, res: Response, _next: NextFunction) => {
  if (err instanceof multer.MulterError) return res.status(422).json({ detail: 'Check the upload field, image count and file size, then retry.' })
  if ((err as {type?:string})?.type==='entity.too.large') return res.status(413).json({detail:'Request too large.'})
  if (err instanceof SyntaxError) return res.status(422).json({ detail: 'Invalid request data. Reload and try again.' })
  sendErr(res,err)
})

// --- Serve frontend (Vite middleware in dev, static dist in prod) ---
const distDir = path.resolve('frontend/dist')
const isProd = production || process.env.NODE_ENV === 'test'
if (production && !fs.existsSync(path.join(distDir, 'index.html'))) throw Error('Build frontend before production startup')

if (isProd) {
  app.use(express.static(distDir))
  app.get('*', (req, res) => {
    if (req.path.startsWith('/api/')) return res.status(404).json({ detail: 'Not found.' })
    res.sendFile(path.join(distDir, 'index.html'))
  })
} else {
  const vite = await createViteServer({
    root: path.resolve('frontend'),
    configFile: path.resolve('frontend/vite.config.js'),
    server: { middlewareMode: true, host: '0.0.0.0', port: PORT, allowedHosts: true },
    appType: 'spa',
  })
  app.use(vite.middlewares)
}

app.listen(PORT, '0.0.0.0', () => {
  console.log(`LabelSure server listening on http://0.0.0.0:${PORT}`)
})
