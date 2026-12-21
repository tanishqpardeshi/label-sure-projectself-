import { spawnSync, spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import type { OcrResult } from './vision.ts'

const root = path.resolve(import.meta.dirname, '..')
const python = () => process.env.LABELSURE_PYTHON || (fs.existsSync(path.join(root, '.venv/bin/python')) ? path.join(root, '.venv/bin/python') : 'python3')
const args = ['-m', 'backend.node_vision']
const limit = 160 * 1024 * 1024
function decode(stdout: string, success: boolean): Record<string, unknown> {
  let result: Record<string, unknown>
  try { result = JSON.parse(stdout) } catch { throw new Error('Image processing unavailable. Check Python dependencies and Tesseract, then retry.') }
  if (!success || result.error) throw new Error(String(result.error || 'Image processing failed. Retry with a clearer image.'))
  return result
}

export function prepareImage(data: Buffer, filename: string, rotation: number, crop: number[] | null) {
  const child = spawnSync(python(), args, {
    cwd: root, input: JSON.stringify({ operation: 'prepare', data: data.toString('base64'), filename, rotation, crop }),
    encoding: 'utf8', timeout: 15000, maxBuffer: limit,
  })
  const result = decode(child.stdout || '', child.status === 0)
  return { display: Buffer.from(String(result.display), 'base64'), metadata: result.metadata as Record<string, unknown> }
}

export function recognizeImage(data: Buffer, imageId: string, metadata: Record<string, unknown>): Promise<OcrResult> {
  return new Promise((resolve, reject) => {
    const child = spawn(python(), args, { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] })
    let output = '', bytes = 0
    const timeout = setTimeout(() => child.kill('SIGKILL'), 45000)
    child.on('error', () => reject(new Error('OCR unavailable. Check Python dependencies and Tesseract, then retry.')))
    child.stdin.on('error', () => { /* exit handler reports failure */ })
    child.stderr.resume() // Never expose subprocess internals or private OCR text in logs.
    child.stdout.on('data', chunk => {
      bytes += chunk.length
      if (bytes > limit) child.kill('SIGKILL')
      else output += chunk.toString()
    })
    child.on('close', code => {
      clearTimeout(timeout)
      try { resolve(decode(output, code === 0) as unknown as OcrResult) } catch (error) { reject(error) }
    })
    child.stdin.end(JSON.stringify({ operation: 'recognize', data: data.toString('base64'), image_id: imageId, metadata }))
  })
}

export function renderSnapshotPdf(snapshot: Record<string, unknown>, images: Record<string, string>): Buffer {
  const child = spawnSync(python(), args, {
    cwd: root, input: JSON.stringify({ operation: 'report', snapshot, images }),
    encoding: 'utf8', timeout: 30000, maxBuffer: limit,
  })
  const result = decode(child.stdout || '', child.status === 0)
  return Buffer.from(String(result.pdf), 'base64')
}
