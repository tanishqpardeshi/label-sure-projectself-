import { spawnSync, spawn } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { initSampleHashes, isValidImage, recognize } from './vision.ts'
import type { OcrResult } from './vision.ts'

const root = path.resolve(import.meta.dirname, '..')
const python = () => process.env.LABELSURE_PYTHON || (fs.existsSync(path.join(root, '.venv/bin/python')) ? path.join(root, '.venv/bin/python') : 'python3')
const args = ['-m', 'backend.node_vision']
const limit = 160 * 1024 * 1024

let pythonVisionAvailable: boolean | null = null
let pythonPdfAvailable: boolean | null = null
let sampleHashesReady = false

function canUsePythonVision(): boolean {
  if (process.env.LABELSURE_PYTHON) return true
  if (pythonVisionAvailable !== null) return pythonVisionAvailable
  const engine = (process.env.OCR_ENGINE || 'tesseract').trim().toLowerCase()
  const probeScript = engine === 'paddle'
    ? 'import PIL, numpy, paddleocr'
    : 'import PIL, subprocess; from pathlib import Path; subprocess.check_output(["tesseract","--version"], timeout=5); d=Path("backend/vision_models"); assert (d/"eng.traineddata").is_file() and (d/"hin.traineddata").is_file()'
  try {
    const probe = spawnSync(python(), ['-c', probeScript], {
      cwd: root,
      timeout: 5000,
      stdio: 'ignore',
    })
    pythonVisionAvailable = probe.status === 0
  } catch {
    pythonVisionAvailable = false
  }
  return pythonVisionAvailable
}

export function ocrServiceStatus(): { available: boolean; engine: string; detail: string } {
  const configured = (process.env.OCR_ENGINE || 'tesseract').trim().toLowerCase()
  if (canUsePythonVision()) {
    return {
      available: true,
      engine: configured,
      detail: `Shared Python vision adapter (${configured}) available.`,
    }
  }
  return {
    available: false,
    engine: 'unavailable',
    detail: 'Python imaging/OCR dependencies (Pillow + Tesseract or PaddleOCR) are unavailable in this runtime. Normal uploads cannot run OCR here.',
  }
}

export function pdfServiceStatus(): string {
  if (process.env.LABELSURE_PYTHON) return 'reportlab'
  if (pythonPdfAvailable === null) {
    try {
      const probe = spawnSync(
        python(),
        ['-c', 'import os, reportlab; from pathlib import Path; d=Path(os.getenv("NOTO_FONT_DIR","").strip() or "/usr/share/fonts/truetype/noto"); assert all((d/f).is_file() for f in ("NotoSans-Regular.ttf","NotoSans-Bold.ttf","NotoSansDevanagari-Regular.ttf"))'],
        { cwd: root, timeout: 5000, stdio: 'ignore' },
      )
      pythonPdfAvailable = probe.status === 0
    } catch {
      pythonPdfAvailable = false
    }
  }
  return pythonPdfAvailable ? 'reportlab' : 'node-fallback'
}

function ensureSampleHashes() {
  if (sampleHashesReady) return
  initSampleHashes(path.join(root, 'samples'))
  sampleHashesReady = true
}

function imageDimensions(data: Buffer): { width: number; height: number } {
  // PNG IHDR dimensions
  if (data.length >= 24 && data.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]))) {
    return { width: data.readUInt32BE(16), height: data.readUInt32BE(20) }
  }
  // JPEG SOF marker dimensions
  if (data.length >= 4 && data[0] === 0xff && data[1] === 0xd8) {
    let offset = 2
    while (offset + 9 < data.length) {
      if (data[offset] !== 0xff) { offset++; continue }
      const marker = data[offset + 1]
      if (marker === 0xd8 || marker === 0x01 || (marker >= 0xd0 && marker <= 0xd7)) { offset += 2; continue }
      if (marker === 0xd9 || marker === 0xda) break
      const segLen = data.readUInt16BE(offset + 2)
      if (segLen < 2) break
      const isSof = marker >= 0xc0 && marker <= 0xcf && marker !== 0xc4 && marker !== 0xc8 && marker !== 0xcc
      if (isSof && offset + 9 <= data.length) {
        return { height: data.readUInt16BE(offset + 5), width: data.readUInt16BE(offset + 7) }
      }
      offset += 2 + segLen
    }
  }
  return { width: 0, height: 0 }
}

const PNG_TRAILER = Buffer.from([0x00, 0x00, 0x00, 0x00, 0x49, 0x45, 0x4e, 0x44, 0xae, 0x42, 0x60, 0x82])
const JPEG_TRAILER = Buffer.from([0xff, 0xd9])

function validateFallbackImage(data: Buffer, filename: string, rotation: number, crop: number[] | null) {
  const check = isValidImage(data)
  if (!check.ok) throw new Error('Unreadable or damaged image. Export a fresh JPEG or PNG and retry.')
  const ext = path.extname(filename).toLowerCase()
  const expectedMedia = ext === '.png' ? 'image/png' : (ext === '.jpg' || ext === '.jpeg') ? 'image/jpeg' : ''
  if (!expectedMedia) throw new Error('Choose a JPEG or PNG image with a .jpg, .jpeg or .png extension.')
  if (check.mediaType !== expectedMedia) throw new Error('File content does not match its extension. Export it as JPEG or PNG.')
  const trailer = check.mediaType === 'image/png' ? PNG_TRAILER : JPEG_TRAILER
  if (data.length < trailer.length || !data.subarray(data.length - trailer.length).equals(trailer)) {
    throw new Error('Unreadable or damaged image. Export a fresh JPEG or PNG and retry.')
  }
  if (![0, 90, 180, 270].includes(rotation)) {
    throw new Error('Use a clockwise rotation of 0, 90, 180 or 270 degrees.')
  }
  const dims = imageDimensions(data)
  if (dims.width <= 0 || dims.height <= 0) {
    throw new Error('Unreadable or damaged image. Export a fresh JPEG or PNG and retry.')
  }
  const width = (rotation === 90 || rotation === 270) ? dims.height : dims.width
  const height = (rotation === 90 || rotation === 270) ? dims.width : dims.height
  if (crop !== null) {
    if (!Array.isArray(crop) || crop.length !== 4 || crop.some((n) => typeof n !== 'number' || !Number.isFinite(n) || n < 0 || n > 1)) {
      throw new Error('Select a rectangular crop within the image, or clear the crop.')
    }
    const [x, y, w, h] = crop
    if (x + w > 1.0000001 || y + h > 1.0000001 || Math.min(w * width, h * height) < 1) {
      throw new Error('Select a larger crop within the image, or clear the crop.')
    }
  }
  return { width, height, originalWidth: dims.width, originalHeight: dims.height }
}

function pdfText(raw: unknown): string {
  return String(raw ?? '')
    .replaceAll('₹', 'Rs. ')
    .replaceAll('—', ' - ')
    .replaceAll('–', '-')
    .replaceAll('·', ' | ')
    .replaceAll('’', "'")
    .replaceAll('‘', "'")
    .replaceAll('“', '"')
    .replaceAll('”', '"')
    .replace(/[^\x20-\x7E]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function pdfEscape(text: string): string {
  return text.replace(/\\/g, '\\\\').replace(/\(/g, '\\(').replace(/\)/g, '\\)')
}

function wrapText(text: string, maxChars: number): string[] {
  const words = pdfText(text).split(' ').filter(Boolean)
  if (!words.length) return ['']
  const lines: string[] = []
  let current = ''
  for (const word of words) {
    if (!current) {
      current = word
    } else if (current.length + 1 + word.length <= maxChars) {
      current += ' ' + word
    } else {
      lines.push(current)
      current = word
    }
  }
  if (current) lines.push(current)
  return lines
}

function renderPureNodePdf(snapshot: Record<string, unknown>): Buffer {
  const pageLines: Array<Array<{ text: string; bold?: boolean; size?: number }>> = [[]]
  let y = 750
  const marginLeft = 46
  const push = (text: string, bold = false, size = 10, gap = 14) => {
    const maxChars = Math.max(40, Math.floor(520 / (size * 0.52)))
    for (const line of wrapText(text, maxChars)) {
      if (y < 54) {
        pageLines.push([])
        y = 750
      }
      pageLines[pageLines.length - 1].push({ text: line, bold, size })
      y -= gap
    }
  }
  const space = (px = 8) => {
    y -= px
    if (y < 54) {
      pageLines.push([])
      y = 750
    }
  }

  push('LabelSure Inspection Report', true, 16, 20)
  push(String(snapshot.watermark || 'DEMO RULES - illustrative checks only'), true, 10, 14)
  space(6)
  push(`Product: ${snapshot.name ?? 'Untitled package'}`, true, 11, 15)
  push(`Analysis ID: ${snapshot.id ?? ''}`)
  push(`Completed: ${snapshot.completed_at ?? ''}`)
  push(`Rule pack version: v${snapshot.version ?? ''} (mode: ${snapshot.mode ?? 'demo'})`)
  push(`Overall outcome: ${snapshot.outcome ?? 'Unverified'}`)
  const ctx = (snapshot.context ?? {}) as Record<string, unknown>
  push(`Context: Category=${ctx.category ?? 'Unknown'} | Origin=${ctx.origin ?? 'unknown'} | Region=${ctx.region || 'Unspecified'} | Date=${ctx.date ?? ''}`)

  const checks = Array.isArray(snapshot.checks) ? snapshot.checks as Array<Record<string, unknown>> : []
  space(10)
  push(`Rule Checks (${checks.length})`, true, 12, 16)
  for (const c of checks) {
    push(`${c.id ?? ''} - ${c.title ?? ''} [${c.outcome ?? 'Unverified'} | ${c.severity ?? ''}]`, true, 10, 13)
    if (c.reason) push(`Reason: ${c.reason}`, false, 9, 12)
    if (c.correction) push(`Action: ${c.correction}`, false, 9, 12)
    space(3)
  }

  const fields = Array.isArray(snapshot.fields) ? snapshot.fields as Array<Record<string, unknown>> : []
  if (fields.length) {
    space(8)
    push(`Extracted Fields (${fields.length})`, true, 12, 16)
    for (const f of fields) {
      const val = [f.value, f.unit].filter(Boolean).join(' ') || String(f.raw ?? '')
      push(`- ${f.label ?? f.key ?? ''}: ${val} (${f.source ?? 'ocr'})`, false, 9, 12)
      if (f.issue) push(`  Note: ${f.issue}`, false, 8, 11)
    }
  }

  const notices = Array.isArray(snapshot.notices) ? snapshot.notices as unknown[] : []
  if (notices.length) {
    space(8)
    push('Notices', true, 12, 16)
    for (const n of notices) push(`- ${String(n)}`, false, 9, 12)
  }

  const india = Array.isArray(snapshot.india) ? snapshot.india as Array<Record<string, unknown>> : []
  if (india.length) {
    space(8)
    push(`India Guidance Checklist (${india.length})`, true, 12, 16)
    for (const item of india.slice(0, 60)) {
      push(`- ${item.id ?? ''} ${item.title ?? ''} [${item.status ?? ''}]`, false, 8, 11)
    }
  }

  space(12)
  push(String(snapshot.disclaimer || 'Preliminary screening only.'), false, 8, 11)

  const objects: string[] = []
  const addObj = (body: string) => {
    objects.push(body)
    return objects.length
  }

  const fontRegularId = addObj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
  const fontBoldId = addObj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>')
  const pageIds: number[] = []
  const pagesIdPlaceholder = addObj('')

  for (const entries of pageLines) {
    let cursorY = 750
    const ops: string[] = ['BT']
    for (const entry of entries) {
      const size = entry.size ?? 10
      const gap = size >= 15 ? 20 : size >= 12 ? 16 : size >= 10 ? 13 : 11
      ops.push(`${entry.bold ? '/F2' : '/F1'} ${size} Tf`)
      ops.push(`1 0 0 1 ${marginLeft} ${cursorY} Tm`)
      ops.push(`(${pdfEscape(entry.text)}) Tj`)
      cursorY -= gap
    }
    ops.push('ET')
    const stream = ops.join('\n')
    const contentId = addObj(`<< /Length ${Buffer.byteLength(stream, 'utf8')} >>\nstream\n${stream}\nendstream`)
    const pageId = addObj(
      `<< /Type /Page /Parent ${pagesIdPlaceholder} 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 ${fontRegularId} 0 R /F2 ${fontBoldId} 0 R >> >> /Contents ${contentId} 0 R >>`,
    )
    pageIds.push(pageId)
  }

  objects[pagesIdPlaceholder - 1] = `<< /Type /Pages /Kids [${pageIds.map((id) => `${id} 0 R`).join(' ')}] /Count ${pageIds.length} >>`
  const catalogId = addObj(`<< /Type /Catalog /Pages ${pagesIdPlaceholder} 0 R >>`)

  let pdf = '%PDF-1.4\n'
  const offsets: number[] = [0]
  for (let i = 0; i < objects.length; i++) {
    offsets.push(Buffer.byteLength(pdf, 'utf8'))
    pdf += `${i + 1} 0 obj\n${objects[i]}\nendobj\n`
  }
  const xrefPos = Buffer.byteLength(pdf, 'utf8')
  pdf += `xref\n0 ${objects.length + 1}\n`
  pdf += '0000000000 65535 f \n'
  for (let i = 1; i <= objects.length; i++) {
    pdf += `${String(offsets[i]).padStart(10, '0')} 00000 n \n`
  }
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root ${catalogId} 0 R >>\nstartxref\n${xrefPos}\n%%EOF\n`
  return Buffer.from(pdf, 'utf8')
}

function decode(stdout: string, success: boolean): Record<string, unknown> {
  let result: Record<string, unknown>
  try { result = JSON.parse(stdout) } catch { throw new Error('Image processing unavailable. Check Python dependencies and Tesseract/PaddleOCR, then retry.') }
  if (!success || result.error) throw new Error(String(result.error || 'Image processing failed. Retry with a clearer image.'))
  return result
}

export function prepareImage(data: Buffer, filename: string, rotation: number, crop: number[] | null) {
  if (!canUsePythonVision()) {
    const dims = validateFallbackImage(data, filename, rotation, crop)
    return {
      display: data,
      metadata: {
        filename,
        width: dims.width,
        height: dims.height,
        original_width: dims.originalWidth,
        original_height: dims.originalHeight,
        rotation,
        crop,
        engine: 'node-validation-only',
      },
    }
  }
  const child = spawnSync(python(), args, {
    cwd: root, input: JSON.stringify({ operation: 'prepare', data: data.toString('base64'), filename, rotation, crop }),
    encoding: 'utf8', timeout: 15000, maxBuffer: limit,
  })
  const result = decode(child.stdout || '', child.status === 0)
  return { display: Buffer.from(String(result.display), 'base64'), metadata: result.metadata as Record<string, unknown> }
}

export interface RecognizeOptions {
  /** Only true for explicit demo sample action (POST /api/sample when LABELSURE_DEMO=1). Never true for real uploads. */
  allowSampleFallback?: boolean
}

export function recognizeImage(
  data: Buffer,
  imageId: string,
  metadata: Record<string, unknown>,
  options: RecognizeOptions = {},
): Promise<OcrResult> {
  if (!canUsePythonVision()) {
    if (options.allowSampleFallback && process.env.LABELSURE_DEMO === '1') {
      ensureSampleHashes()
      return Promise.resolve(recognize(data, imageId))
    }
    return Promise.reject(
      new Error('OCR unavailable in this preview runtime. Install Python Pillow and Tesseract or PaddleOCR, or use the labelled Demo sample action.'),
    )
  }
  return new Promise((resolve, reject) => {
    const child = spawn(python(), args, { cwd: root, stdio: ['pipe', 'pipe', 'pipe'] })
    let output = '', bytes = 0
    const timeout = setTimeout(() => child.kill('SIGKILL'), 45000)
    child.on('error', () => reject(new Error('OCR unavailable. Check Python dependencies and Tesseract/PaddleOCR, then retry.')))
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
  if (!canUsePythonVision()) {
    return renderPureNodePdf(snapshot)
  }
  const child = spawnSync(python(), args, {
    cwd: root, input: JSON.stringify({ operation: 'report', snapshot, images }),
    encoding: 'utf8', timeout: 30000, maxBuffer: limit,
  })
  const result = decode(child.stdout || '', child.status === 0)
  return Buffer.from(String(result.pdf), 'base64')
}
