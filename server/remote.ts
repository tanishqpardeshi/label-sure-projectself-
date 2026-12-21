import { Client as Postgres } from 'pg'
import { Client as Minio } from 'minio'
import { serialize, deserialize } from 'node:v8'
import { createHash } from 'node:crypto'
import { buffer } from 'node:stream/consumers'
import type { db } from './store.ts'

type Snapshot = { format: number; data: typeof db }
type Objects = { put(key: string, data: Buffer): Promise<void>; get(key: string): Promise<Buffer>; beforeRemove?(): Promise<void>; remove?(key: string): Promise<void> }
type Metadata = { check?():Promise<void>; load(): Promise<Buffer | undefined>; save(data: Buffer): Promise<void> }
const hash = (data: Buffer) => createHash('sha256').update(data).digest('hex')

// Immutable content keys keep the last SQL snapshot readable across failed uploads.
export function remoteCheckpoint(sql: Metadata, objects: Objects) {
  const uploaded = new Set<string>()
  let cleanup = new Set<string>()
  let queue = Promise.resolve()
  return {
    async read() {
      await queue.catch(() => undefined)
      queue = Promise.resolve()
      const raw = await sql.load()
      if (!raw) return null
      const saved = deserialize(raw)
      if (saved.format !== 1 || !(saved.data.blobs instanceof Map)) throw Error('Invalid remote checkpoint')
      uploaded.clear()
      cleanup = new Set<string>(saved.cleanup ?? [])
      for (const [id, key] of saved.data.blobs) {
        const bytes = await objects.get(key)
        if (hash(bytes) !== key) throw Error('Evidence integrity check failed')
        saved.data.blobs.set(id, bytes)
        uploaded.add(key)
      }
      return saved
    },
    pendingCleanup:()=>cleanup.size,
    write(snapshot: Snapshot, retryCleanup=false) {
      const pending = new Map<string, Buffer>()
      const blobs = new Map<string, string>()
      for (const [id, bytes] of snapshot.data.blobs) {
        const key = hash(bytes)
        blobs.set(id, key)
        if (!uploaded.has(key)) pending.set(key, bytes)
      }
      const data = { ...snapshot.data, blobs }
      queue = queue.then(async () => {
        await sql.check?.()
        const live = new Set(blobs.values())
        const removed = [...uploaded].filter(key=>!live.has(key))
        if (removed.length || retryCleanup) await objects.beforeRemove?.()
        for (const [key, bytes] of pending) {
          if (!uploaded.has(key)) await objects.put(key, bytes)
          uploaded.add(key)
        }
        // Persist a retry list before removing bytes. Shared hashes remain live.
        cleanup = new Set([...cleanup,...removed].filter(key=>!live.has(key)))
        await sql.save(serialize({format:snapshot.format,data,cleanup:[...cleanup]}))
        if (cleanup.size && (removed.length || retryCleanup)) {
          if (!objects.remove) throw Error('Evidence cleanup unavailable')
          for (const key of cleanup) {
            await objects.remove(key)
            uploaded.delete(key)
          }
          await sql.save(serialize({format:snapshot.format,data}))
          cleanup.clear()
        }
      })
      return queue
    },
  }
}

export class WriteConflict extends Error {}

// One atomic compare-and-swap per request, including the initial insert.
export function versionedMetadata(pg: Pick<Postgres, 'query'>): Metadata {
  let revision: string | null = null
  return {
    async load() {
      const row = (await pg.query('SELECT payload, revision FROM labelsure_node_state WHERE id=1')).rows[0]
      revision = row?.revision ?? null
      return row?.payload
    },
    async check() {
      const current=(await pg.query('SELECT revision FROM labelsure_node_state WHERE id=1')).rows[0]
      if ((current?.revision ?? null)!==revision) throw new WriteConflict('Checkpoint changed')
    },
    async save(data) {
      const result = revision === null
        ? await pg.query('INSERT INTO labelsure_node_state(id,payload) VALUES (1,$1) ON CONFLICT DO NOTHING RETURNING revision', [data])
        : await pg.query('UPDATE labelsure_node_state SET payload=$1, revision=revision+1 WHERE id=1 AND revision=$2 RETURNING revision', [data, revision])
      if (!result.rowCount) throw new WriteConflict('Checkpoint changed')
      revision = result.rows[0].revision
    },
  }
}

export async function connectRemote(env: NodeJS.ProcessEnv) {
  const endpoint = new URL(env.S3_ENDPOINT!)
  const bucket = env.S3_BUCKET!
  const client = new Minio({
    endPoint: endpoint.hostname, port: Number(endpoint.port) || undefined,
    useSSL: endpoint.protocol === 'https:', accessKey: env.S3_ACCESS_KEY!,
    secretKey: env.S3_SECRET_KEY!, region: env.S3_REGION || 'us-east-1', pathStyle: true,
  })
  if (!await client.bucketExists(bucket)) throw Error('Private bucket unavailable')
  const pg = new Postgres({ connectionString: env.DATABASE_URL, connectionTimeoutMillis: 10000 })
  pg.on('error', () => { console.error('PostgreSQL writer disconnected'); process.exit(1) })
  await pg.connect()
  try {
    await pg.query('BEGIN')
    await pg.query('SELECT pg_advisory_xact_lock(724910531)')
    await pg.query('CREATE TABLE IF NOT EXISTS labelsure_node_state (id integer PRIMARY KEY CHECK(id=1), payload bytea NOT NULL)')
    await pg.query('ALTER TABLE labelsure_node_state ADD COLUMN IF NOT EXISTS revision bigint NOT NULL DEFAULT 1')
    await pg.query('COMMIT')
    const store = remoteCheckpoint(versionedMetadata(pg), {
      put: async (key, bytes) => { await client.putObject(bucket, 'labelsure/'+key, bytes) },
      async beforeRemove() {
        // A delete marker alone cannot confirm erasure of historical versions.
        if ((await client.getBucketVersioning(bucket)).Status) throw Error('Versioned storage needs operator cleanup')
      },
      async remove(key) {
        const name = 'labelsure/'+key
        await client.removeObject(bucket,name)
        try { await client.statObject(bucket,name) }
        catch (error) {
          if (['NotFound','NoSuchKey'].includes(String((error as {code?:string}).code))) return
          throw error
        }
        throw Error('Object still present')
      },
      get: async key => buffer(await client.getObject(bucket, 'labelsure/'+key)),
    })
    // Serialize object I/O across writers so a concurrent upload cannot race a deletion.
    async function locked<T>(work:()=>Promise<T>) {
      await pg.query('SELECT pg_advisory_lock(724910531)')
      try { return await work() }
      finally { await pg.query('SELECT pg_advisory_unlock(724910531)') }
    }
    return { read:()=>locked(store.read), pendingCleanup:store.pendingCleanup,
      write:(snapshot:Snapshot,retry=false)=>locked(()=>store.write(snapshot,retry)), close: () => pg.end() }
  } catch (error) { await pg.end(); throw error }
}
