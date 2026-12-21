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
