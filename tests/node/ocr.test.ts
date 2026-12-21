import assert from 'node:assert/strict'
import fs from 'node:fs'
import test from 'node:test'
import { prepareImage, recognizeImage } from '../../server/ocr.ts'

const front = fs.readFileSync('samples/front.png')
test('real Tesseract reads renamed sample bytes and maps evidence to the panel', async () => {
  const image = prepareImage(front, 'renamed.png', 0, null)
  const result = await recognizeImage(image.display, 'real', image.metadata)
  assert.match(result.engine, /tesseract/i)
  assert.ok(result.lines.some(line => /120\s*g/.test(line.text)))
  assert.ok(result.lines.every(line => line.image_id === 'real' && line.box.every(n => n >= 0 && n <= 1)))
})
test('arbitrary blank front.png has no predefined declarations', async () => {
  const image = prepareImage(fs.readFileSync('samples/blank.png'), 'front.png', 0, null)
  const result = await recognizeImage(image.display, 'blank', image.metadata)
  assert.match(result.engine, /tesseract/i)
  assert.deepEqual(result.lines, [])
})
test('crop excludes quantity and evidence stays in full-panel coordinates', async () => {
  const image = prepareImage(front, 'front.png', 0, [0, 0, 1, 0.4])
  const result = await recognizeImage(image.display, 'crop', image.metadata)
  assert.ok(result.lines.length > 0)
  assert.ok(result.lines.every(line => line.box[1] + line.box[3] <= 0.401))
  assert.ok(!result.lines.some(line => /120/.test(line.text)))
})
test('rotation transforms displayed pixels and dimensions', () => {
  const image = prepareImage(front, 'front.png', 90, null)
  assert.equal(image.metadata.width, 740)
  assert.equal(image.metadata.height, 900)
  assert.equal(image.metadata.rotation, 90)
})
test('rejects truncated files, invalid rotation and invalid crop', () => {
  assert.throws(() => prepareImage(front.subarray(0, 100), 'front.png', 0, null), /damaged|unavailable/i)
  assert.throws(() => prepareImage(front, 'front.png', 45, null), /rotation/)
  assert.throws(() => prepareImage(front, 'front.png', 0, [0.9, 0, 0.5, 1]), /crop/)
})
test('missing Python engine produces an actionable failure', async () => {
  const before = process.env.LABELSURE_PYTHON
  process.env.LABELSURE_PYTHON = '/nonexistent/labelsure-python'
  try { await assert.rejects(recognizeImage(front, 'outage', {}), /unavailable/) }
  finally {
    if (before === undefined) delete process.env.LABELSURE_PYTHON
    else process.env.LABELSURE_PYTHON = before
  }
})
