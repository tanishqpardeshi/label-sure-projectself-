import { demoAccounts, validateEnvironment } from './security.ts'
import crypto from 'node:crypto'
import { connectRemote } from './remote.ts'
import path from 'node:path'
import { openCheckpoint } from './persistence.ts'
import { demoPack, validatePack } from './engine.ts'
import type { Pack } from './engine.ts'

export type Role = 'manufacturer' | 'inspector' | 'maintainer' | 'consumer' | 'msme'
export const ROLES: Role[] = ['manufacturer', 'inspector', 'maintainer', 'consumer', 'msme']
export const NAMES = ['Aarav Mehta', 'Mira Rao', 'Dev Shah', 'Asha Nair', 'Neha Shah']

export interface User {
  id: string
  email: string
  name: string
  role: Role
  password_hash?: string
  active: boolean
  prefs: Record<'assignment' | 'batch' | 'review' | 'rules', boolean>
}

export interface SessionRow {
  id: string
  user_id: string
  expires_at: string
}

export interface RuleSetRow {
  version: number
  created_at: string
  state: 'draft' | 'published' | 'archived'
  pack: Pack
  reviewer: string
  reviewer_id: string | null
  reviewer_note: string
  published_at: string
}

export interface ImageRow {
  requestId?: string
  requestDigest?: string
  id: string
  analysis_id: string
  filename: string
  panel: string
  size_bytes: number
  media_type: string
  info: Record<string, unknown>
  status: 'ready' | 'processing' | 'completed' | 'failed'
  storage_key: string
  created_at: string
}

export interface FlagRow {
  id: string
  analysis_id: string
  actor_id: string
  created_at: string
  status: 'open' | 'accepted' | 'rejected' | 'resolved' | 'confirmed' | 'dismissed'
  reviewer_id: string | null
  decided_at: string | null
  revision_id: string | null
  data: Record<string, unknown>
}

export interface AnalysisRow {
  id: string
  owner_id: string
  assigned_id: string | null
  kind: 'standard' | 'revision' | 'complaint'
  name: string
  context: Record<string, unknown>
  created_at: string
  updated_at: string
  status: 'draft' | 'queued' | 'processing' | 'completed' | 'failed' | 'cancelled'
  raw_ocr?: string[]
  transitions?: {status: string; at: string}[]
  attempts?: number
  stage: string
  error: string
  version: number | null
  outcome: string
  needs_review: boolean
  parent_id: string | null
  snapshot: Record<string, unknown> | null
}

export interface GenericRecord {
  id: string
  owner_id: string
  kind: string
  analysis_id: string | null
  data: Record<string, unknown>
  unique_key: string | null
  created_at: string
}

export interface AuditEvent {
  id: string
  actor_id: string | null
  action: string
  target_id: string
  created_at: string
}

export function uid(): string {
  return crypto.randomBytes(12).toString('hex')
}

export function now(): string {
  return new Date().toISOString()
}

export function digest(value: string): string {
  return crypto.createHash('sha256').update(value).digest('hex')
}

export function packDigest(pack: Pack): string {
  return crypto.createHash('sha256').update(stableStringify(pack)).digest('hex')
}

function stableStringify(obj: unknown): string {
  if (obj === null || typeof obj !== 'object') return JSON.stringify(obj)
  if (Array.isArray(obj)) return '[' + obj.map(stableStringify).join(',') + ']'
  const entries = Object.entries(obj as Record<string, unknown>).sort(([a], [b]) => a.localeCompare(b))
  return '{' + entries.map(([k, v]) => JSON.stringify(k) + ':' + stableStringify(v)).join(',') + '}'
}

// Working maps are checkpointed privately before API responses and at OCR stages.
export const db = {
  users: new Map<string, User>(),
  sessions: new Map<string, SessionRow>(),
  ruleSets: new Map<number, RuleSetRow>(),
  analyses: new Map<string, AnalysisRow>(),
  images: new Map<string, ImageRow>(),
  blobs: new Map<string, Buffer>(),
  flags: new Map<string, FlagRow>(),
  records: new Map<string, GenericRecord>(),
  uniqueRecords: new Map<string, string>(),
  audits: [] as AuditEvent[],
  heartbeat: now(),
  retentionDays: null as number|null,
}

let checkpoint: ReturnType<typeof openCheckpoint> | Awaited<ReturnType<typeof connectRemote>> | undefined
let storageFailed = false
let restored = false
export function closeStorage() { return checkpoint?.close() }
export async function initializeStorage() {
  validateEnvironment(process.env)
  checkpoint = process.env.LABELSURE_STORAGE === 'postgres-s3' ? await connectRemote(process.env) : openCheckpoint(path.resolve(process.env.LABELSURE_NODE_DATA || '.local/node'))
  await refreshStorage(true)
}

export async function refreshStorage(startup = false) {
  if (!checkpoint || (!startup && process.env.LABELSURE_STORAGE !== 'postgres-s3')) return
  const stored = await checkpoint.read() as { format?: number; data?: typeof db } | null
  if (stored) {
    if (stored.format !== 1 || !stored.data) throw new Error('Unsupported Node checkpoint format. Preserve the file for operator recovery.')
    for (const [key, value] of Object.entries(db)) {
      if (value instanceof Map && !(stored.data[key as keyof typeof db] instanceof Map)) throw new Error('Invalid Node checkpoint; refusing to overwrite it.')
    }
    restored=true
    Object.assign(db, stored.data)
    if (!startup) return
    for (const analysis of db.analyses.values()) {
      if (['queued', 'processing'].includes(analysis.status)) {
        analysis.status = 'failed'
        analysis.transitions?.push({status:'failed',at:now()})
        analysis.stage = 'Interrupted'
        analysis.error = 'Server restarted during processing. Retry this saved inspection.'
      }
    }
  }
}
export function pendingCleanup() {
  return checkpoint && 'pendingCleanup' in checkpoint ? checkpoint.pendingCleanup() : 0
}
export async function persist(retryCleanup=false) {
  if (!checkpoint) return
  if (storageFailed) throw new Error('Storage unavailable. Restart after operator recovery.')
  try { await checkpoint.write({ format: 1, data: db },retryCleanup) }
  catch (error) { storageFailed = process.env.LABELSURE_STORAGE !== 'postgres-s3'; throw error }
}

export function bootstrap() {
  if (!restored && db.ruleSets.size === 0) {
    const pack = demoPack(1)
    const checked = validatePack(pack)
    if (!checked.valid) throw new Error('Initial demo pack failed validation')
    db.ruleSets.set(1, {
      version: 1,
      created_at: now(),
      state: 'published',
      pack,
      reviewer: 'Synthetic fixture suite',
      reviewer_id: null,
      reviewer_note: '',
      published_at: now(),
    })
  }
  const demoEnabled = demoAccounts(process.env)
  if (demoEnabled) {
    ROLES.forEach((role, idx) => {
      const email = `${role}@demo.invalid`
      const exists = Array.from(db.users.values()).some((u) => u.email === email)
      if (!exists) {
        const id = uid()
        db.users.set(id, {
          id,
          email,
          name: NAMES[idx],
          role,
          active: true,
          prefs: { assignment: true, batch: true, review: true, rules: true },
        })
      }
    })
  }
}

export function activeRuleSet(): RuleSetRow | undefined {
  for (const r of db.ruleSets.values()) {
    if (r.state === 'published') return r
  }
  return undefined
}

export function audit(actorId: string | null, action: string, targetId: string) {
  db.audits.push({ id: uid(), actor_id: actorId, action, target_id: targetId, created_at: now() })
}

export function addUniqueRecord(
  ownerId: string,
  kind: string,
  uniqueKey: string,
  data: Record<string, unknown>,
  analysisId: string | null = null,
): GenericRecord | null {
  if (db.uniqueRecords.has(uniqueKey)) return null
  const rec: GenericRecord = {
    id: uid(),
    owner_id: ownerId,
    kind,
    analysis_id: analysisId,
    data,
    unique_key: uniqueKey,
    created_at: now(),
  }
  db.records.set(rec.id, rec)
  db.uniqueRecords.set(uniqueKey, rec.id)
  return rec
}

export function notify(
  userId: string,
  topic: 'assignment' | 'batch' | 'review' | 'rules',
  message: string,
  key: string,
  analysisId: string | null = null,
) {
  const user = db.users.get(userId)
  if (!user || !user.active || user.prefs[topic] === false) return
  addUniqueRecord(
    userId,
    'notification',
    `alert-${userId}-${key}`,
    { message, topic, read: false },
    analysisId,
  )
}

export function scopedAnalyses(user: User): AnalysisRow[] {
  return Array.from(db.analyses.values()).filter((a) =>
    user.role === 'inspector' ? a.owner_id === user.id || a.assigned_id === user.id : a.owner_id === user.id,
  )
}

export function accessibleAnalysis(user: User, id: string, standardOnly = false): AnalysisRow | null {
  if (user.role === 'maintainer') return null
  const a = db.analyses.get(id)
  if (!a) return null
  const allowed = user.role === 'inspector' ? a.owner_id === user.id || a.assigned_id === user.id : a.owner_id === user.id
  if (!allowed) return null
  if (standardOnly && a.kind === 'complaint') return null
  return a
}

export function analysisImages(analysisId: string): ImageRow[] {
  return Array.from(db.images.values())
    .filter((i) => i.analysis_id === analysisId)
    .sort((a, b) => a.created_at.localeCompare(b.created_at))
}

export function imageData(img: ImageRow) {
  return {
    id: img.id,
    panel: img.panel,
    filename: img.filename,
    status: img.status,
    metadata: Object.fromEntries(Object.entries(img.info).filter(([key]) => key !== 'original_storage_key')),
  }
}

export function summary(a: AnalysisRow) {
  return {
    id: a.id,
    owner_id: a.owner_id,
    assigned_id: a.assigned_id,
    kind: a.kind,
    name: a.name,
    context: a.context,
    created_at: a.created_at,
    updated_at: a.updated_at,
    status: a.status,
    error: a.error,
    stage: a.stage,
    version: a.version,
    outcome: a.outcome,
    needs_review: a.needs_review,
    parent_id: a.parent_id,
    images: [],
    snapshot: null,
    flags: [],
    children: [],
  }
}

export function detail(a: AnalysisRow) {
  const d: Record<string, unknown> = summary(a)
  d.snapshot = a.snapshot
  d.transitions = a.transitions
  if (a.status === "failed") d.raw_ocr = a.raw_ocr
  d.images = a.snapshot
    ? (a.snapshot.images as unknown[])
    : analysisImages(a.id).map(imageData)
  d.flags = Array.from(db.flags.values())
    .filter((f) => f.analysis_id === a.id)
    .map((f) => ({
      ...f.data,
      id: f.id,
      created_at: f.created_at,
      status: f.status,
      revision_id: f.revision_id,
      decided_at: f.decided_at,
    }))
  d.children = Array.from(db.analyses.values())
    .filter((c) => c.parent_id === a.id && c.owner_id === a.owner_id && c.assigned_id === a.assigned_id)
    .map((c) => ({ id: c.id, name: c.name }))
  return d
}

export function publicUser(u: User) {
  return { id: u.id, email: u.email, name: u.name, role: u.role, prefs: u.prefs }
}
