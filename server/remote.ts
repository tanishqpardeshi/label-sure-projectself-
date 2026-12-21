import { Client as Postgres } from 'pg'
import { Client as Minio } from 'minio'
import { serialize, deserialize } from 'node:v8'
import { createHash } from 'node:crypto'
import { buffer } from 'node:stream/consumers'
import type { db } from './store.ts'

type Snapshot = { format: number; data: typeof db }
type Objects = { put(key: string, data: Buffer): Promise<void>; get(key: string): Promise<Buffer> }
type Metadata = { load(): Promise<Buffer | undefined>; save(data: Buffer): Promise<void> }
const hash = (data: Buffer) => createHash('sha256').update(data).digest('hex')

// Immutable content keys keep the last SQL snapshot readable across failed uploads.
export function remoteCheckpoint(sql: Metadata, objects: Objects) {
  const uploaded = new Set<string>()
  let queue = Promise.resolve()
  return {
    async read() {
      const raw = await sql.load()
      if (!raw) return null
      const saved = deserialize(raw)
      if (saved.format !== 1 || !(saved.data.blobs instanceof Map)) throw Error('Invalid remote checkpoint')
      for (const [id, key] of saved.data.blobs) {
        const bytes = await objects.get(key)
        if (hash(bytes) !== key) throw Error('Evidence integrity check failed')
        saved.data.blobs.set(id, bytes)
        uploaded.add(key)
      }
      return saved
    },
    write(snapshot: Snapshot) {
      const pending = new Map<string, Buffer>()
      const blobs = new Map<string, string>()
      for (const [id, bytes] of snapshot.data.blobs) {
        const key = hash(bytes)
        blobs.set(id, key)
        if (!uploaded.has(key)) pending.set(key, bytes)
      }
      const raw = serialize({ format: snapshot.format, data: { ...snapshot.data, blobs } })
      queue = queue.then(async () => {
        for (const [key, bytes] of pending) {
          if (!uploaded.has(key)) await objects.put(key, bytes)
          uploaded.add(key)
        }
        await sql.save(raw)
      })
      return queue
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
    if (!(await pg.query('SELECT pg_try_advisory_lock(724910531) AS held')).rows[0].held)
      throw Error('Another LabelSure writer is active')
    await pg.query('CREATE TABLE IF NOT EXISTS labelsure_node_state (id integer PRIMARY KEY CHECK(id=1), payload bytea NOT NULL)')
    const store = remoteCheckpoint({
      load: async () => (await pg.query('SELECT payload FROM labelsure_node_state WHERE id=1')).rows[0]?.payload,
      save: async data => { await pg.query('INSERT INTO labelsure_node_state VALUES (1,$1) ON CONFLICT(id) DO UPDATE SET payload=EXCLUDED.payload', [data]) },
    }, {
      put: async (key, bytes) => { await client.putObject(bucket, 'labelsure/'+key, bytes) },
      get: async key => buffer(await client.getObject(bucket, 'labelsure/'+key)),
    })
    return { ...store, close: () => pg.end() }
  } catch (error) { await pg.end(); throw error }
}
