import assert from 'node:assert/strict'
import test from 'node:test'
import { remoteCheckpoint } from '../../server/remote.ts'
import { db } from '../../server/store.ts'
import { apiGuard, validateEnvironment } from '../../server/security.ts'
import type { Request, Response } from 'express'

test('object bytes stay outside SQL, failed upload preserves preceding checkpoint', async () => {
  const files = new Map<string, Buffer>()
  let row: Buffer | undefined
  const sql = { load: async () => row, save: async (raw: Buffer) => { row = raw } }
  const objects = {
    put: async (key: string, bytes: Buffer) => { files.set(key, bytes) },
    get: async (key: string) => files.get(key)!,
  }
  const bytes = Buffer.from('private test evidence')
  const data = { ...db, blobs: new Map([['panel', bytes]]) }
  await remoteCheckpoint(sql, objects).write({ format: 1, data })
  assert.ok(row && !row.includes(bytes))
  const failing = remoteCheckpoint(sql, { ...objects, put: async () => { throw Error('offline') } })
  data.blobs.set('panel', Buffer.from('changed'))
  await assert.rejects(failing.write({ format: 1, data }), /offline/)
  assert.deepEqual((await remoteCheckpoint(sql, objects).read()).data.blobs.get('panel'), bytes)
  await assert.rejects(remoteCheckpoint(sql, { ...objects, get: async () => Buffer.alloc(0) }).read(), /integrity/)
})

test('production requires complete storage, TLS, explicit secure sessions and disabled demo', () => {
  const env = { NODE_ENV: 'production', LABELSURE_STORAGE: 'postgres-s3',
    DATABASE_URL: 'postgresql://db/pilot?sslmode=verify-full', S3_ENDPOINT: 'https://objects.example',
    S3_BUCKET: 'private', S3_ACCESS_KEY: 'test', S3_SECRET_KEY: 'test',
    APP_ORIGIN: 'https://app.example', SESSION_SECRET: 'x'.repeat(32),
    SESSION_TTL_SECONDS: '3600', COOKIE_SECURE: 'true', LABELSURE_DEMO: '0' }
  validateEnvironment({})
  validateEnvironment(env)
  for (const key of Object.keys(env).slice(1)) assert.throws(() => validateEnvironment({ ...env, [key]: undefined }))
  for (const patch of [{ COOKIE_SECURE: 'false' }, { LABELSURE_DEMO: '1' }, { SESSION_SECRET: 'short' },
    { SESSION_TTL_SECONDS: '0' }, { S3_ENDPOINT: 'http://objects.example' }, { DATABASE_URL: 'postgres://db/pilot' }])
    assert.throws(() => validateEnvironment({ ...env, ...patch }))
})

test('origin comparison is exact and throttling is per client', () => {
  const guard = apiGuard('https://app.example')
  function call(origin: string, ip = 'one') {
    let status = 0
    const res = { status(code: number) { status = code; return { json() {} } } } as unknown as Response
    guard({ headers: { origin }, ip } as Request, res, () => { status = 200 })
    return status
  }
  assert.equal(call('https://app.example.invalid'), 403)
  for (let i = 0; i < 180; i++) assert.equal(call('https://app.example'), 200)
  assert.equal(call('https://app.example'), 429)
  assert.equal(call('https://app.example', 'two'), 200)
})

import { versionedMetadata, WriteConflict } from '../../server/remote.ts'
import { compareCodes } from '../../server/vision.ts'

test('stale checkpoint cannot overwrite a concurrent insert or update', async () => {
  let revision = 0
  let payload: Buffer
  const client = { async query(statement: string, args: [Buffer, number]) {
    if (statement.startsWith('SELECT')) return { rows: revision ? [{ payload, revision }] : [] }
    if ((args[1] ?? 0) !== revision) return { rowCount: 0 }
    payload = args[0]
    return { rowCount: 1, rows: [{ revision: ++revision }] }
  } } as unknown as Parameters<typeof versionedMetadata>[0]
  const a = versionedMetadata(client), b = versionedMetadata(client)
  for (const value of ['first', 'second']) {
    await Promise.all([a.load(), b.load()])
    await a.save(Buffer.from(value))
    await assert.rejects(b.save(Buffer.from('stale')), WriteConflict)
    assert.equal((await b.load())?.toString(), value)
  }
})

test('barcode comparison rechecks format and checksum before catalogue lookup', () => {
  const compare = (code: string) => compareCodes([{ engine: 'test', lines: [], codes: [
    { image_id: 'a', box: [0,0,1,1], code, format: 'EAN-13', valid: true, gtin: code },
  ] }], [])[0]
  assert.equal(compare('9506000134352').valid, true)
  assert.equal(compare('9506000134353').valid, false)
  assert.equal(compare('09506000134352').source, null)
})

import { integration } from '../../server/integrations.ts'

test('external integrations cannot be activated by a flag alone', () => {
  assert.equal(integration('scale', {}).status, 'disabled')
  assert.equal(integration('legal', { ENABLE_LEGAL_PACKS: '1' }).status, 'unconfigured')
})

test('PostgreSQL binds checkpoint bytes and revision separately from SQL', async () => {
  const statements: Array<[string,unknown[]]> = []
  const revision='opaque-revision'
  const pg={async query(text:string,values:unknown[]=[]){
    statements.push([text,values])
    return {rowCount:1,rows:[{revision}]}
  }} as unknown as Parameters<typeof versionedMetadata>[0]
  const store=versionedMetadata(pg)
  const payload=Buffer.from("label with ' and $1")
  await store.save(payload)
  await store.load()
  await store.save(payload)
  const writes=statements.filter(([query])=>!query.startsWith('SELECT'))
  assert.equal(writes.length,2)
  for(const [query,values] of writes){
    assert.ok(!query.includes(payload.toString()) && !query.includes(revision))
    assert.match(query,/\$1/)
    assert.equal(values[0],payload)
  }
  assert.match(writes[1][0],/revision=\$2/)
  assert.deepEqual(writes[1][1],[payload,revision])
})
