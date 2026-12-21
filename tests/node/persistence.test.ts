import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test from 'node:test'
import { openCheckpoint } from '../../server/persistence.ts'

test('atomic private checkpoint preserves Maps and bytes and excludes concurrent writers', () => {
  fs.mkdirSync('.local', { recursive: true })
  const directory = fs.mkdtempSync(path.resolve('.local/checkpoint-test-'))
  try {
    const first = openCheckpoint(directory)
    const state = { format: 1, rows: new Map([['image', Buffer.from('synthetic')]]) }
    first.write(state)
    assert.throws(() => openCheckpoint(directory), /already open/)
    first.close()
    const second = openCheckpoint(directory)
    assert.deepEqual(second.read(), state)
    second.close()
    const bytes = fs.readFileSync(path.join(directory, 'state.bin'))
    assert.ok(bytes.length > 0)
    assert.equal(fs.statSync(directory).mode & 0o777, 0o700)
    assert.equal(fs.statSync(path.join(directory, 'state.bin')).mode & 0o777, 0o600)
  } finally { fs.rmSync(directory, { recursive: true, force: true }) }
})

test('corrupt checkpoint is rejected without replacing its contents', () => {
  fs.mkdirSync('.local', { recursive: true })
  const directory = fs.mkdtempSync(path.resolve('.local/checkpoint-corrupt-'))
  const store = openCheckpoint(directory)
  try {
    fs.writeFileSync(path.join(directory, 'state.bin'), 'corrupt')
    assert.throws(() => store.read())
    assert.equal(fs.readFileSync(path.join(directory, 'state.bin'), 'utf8'), 'corrupt')
  } finally { store.close(); fs.rmSync(directory, { recursive: true, force: true }) }
})
