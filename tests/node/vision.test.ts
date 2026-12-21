import assert from 'node:assert/strict'
import fs from 'node:fs'
import test from 'node:test'
import { initSampleHashes, recognize } from '../../server/vision.ts'

initSampleHashes()
test('unrelated image called front.png never receives front fixture readings', () => {
  const bytes = fs.readFileSync('samples/blank.png')
  const result = recognize(bytes, 'arbitrary', 'front.png')
  assert.deepEqual(result.lines, [])
})
test('genuine sample bytes are recognized under a different filename', () => {
  const result = recognize(fs.readFileSync('samples/front.png'), 'renamed', 'renamed.png')
  assert.equal(result.engine, 'sample-fixture-ocr')
  assert.ok(result.lines.some(line => line.text === 'Net Quantity: 120 g'))
  assert.ok(result.lines.every(line => line.image_id === 'renamed'))
})
test('unknown bytes with a sample filename do not select a fixture', () => {
  const result = recognize(Buffer.from('not the sample'), 'unknown', 'front.png')
  assert.deepEqual(result.lines, [])
  assert.equal(result.engine, 'node-preview-stub')
})
