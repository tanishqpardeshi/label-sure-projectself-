import crypto from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'
import type { FieldItem, RegionItem } from './engine.ts'
import { uid } from './store.ts'

export interface OcrCode {
  image_id: string
  box: [number, number, number, number]
  format: string
  code: string
  gtin: string | null
  valid: boolean | null
}

export interface OcrResult {
  engine: string
  lines: RegionItem[]
  codes: OcrCode[]
}

const CATALOGUE: Record<string, { product_name: string; net_quantity: string; unit: string }> = {
  '09506000134352': { product_name: 'Potato Chips', net_quantity: '150', unit: 'g' },
}

// Known synthetic sample layouts matching samples/generate.py coordinates.
interface SampleSpec {
  lines: Array<{ text: string; box: [number, number, number, number]; confidence: number }>
  codes?: Array<{ format: string; code: string; box: [number, number, number, number] }>
}

const pxBox = (x: number, y: number, w: number, h: number, iw: number, ih: number): [number, number, number, number] => [
  Math.max(0, Math.min(1, x / iw)),
  Math.max(0, Math.min(1, y / ih)),
  Math.max(0.01, Math.min(1, w / iw)),
  Math.max(0.01, Math.min(1, h / ih)),
]

const SAMPLE_SPECS: Record<string, SampleSpec> = {
  'front.png': {
    lines: [
      { text: 'Sunfield', box: pxBox(58, 139, 430, 118, 900, 740), confidence: 0.99 },
      { text: 'Product: Potato Chips', box: pxBox(58, 327, 480, 56, 900, 740), confidence: 0.98 },
      { text: 'Net Quantity: 120 g', box: pxBox(58, 417, 430, 56, 900, 740), confidence: 0.99 },
      { text: 'Classic salted', box: pxBox(58, 558, 280, 48, 900, 740), confidence: 0.97 },
    ],
  },
  'zero.png': {
    lines: [
      { text: 'Sunfield', box: pxBox(58, 139, 430, 118, 900, 740), confidence: 0.99 },
      { text: 'Product: Potato Chips', box: pxBox(58, 327, 480, 56, 900, 740), confidence: 0.98 },
      { text: 'Net Quantity: 0 g', box: pxBox(58, 417, 385, 56, 900, 740), confidence: 0.99 },
      { text: 'Classic salted', box: pxBox(58, 558, 280, 48, 900, 740), confidence: 0.97 },
    ],
  },
  'back.png': {
    lines: [
      { text: 'MRP: ₹ 40.00', box: pxBox(58, 155, 290, 50, 900, 765), confidence: 0.98 },
      { text: 'Unit price: Rs. 0.33/g', box: pxBox(58, 241, 470, 56, 900, 765), confidence: 0.97 },
      { text: 'Manufactured: 2025-01-15', box: pxBox(58, 327, 560, 54, 900, 765), confidence: 0.99 },
      { text: 'Use by: 2025-06-15', box: pxBox(58, 413, 430, 54, 900, 765), confidence: 0.98 },
      { text: 'Batch: K432', box: pxBox(58, 499, 270, 52, 900, 765), confidence: 0.98 },
      { text: 'Country of origin: India', box: pxBox(58, 585, 520, 54, 900, 765), confidence: 0.99 },
    ],
  },
  'warning.png': {
    lines: [
      { text: 'MRP: ₹ 40.00', box: pxBox(58, 155, 290, 50, 900, 765), confidence: 0.98 },
      { text: 'Unit price: Rs. 0.33/g', box: pxBox(58, 241, 470, 56, 900, 765), confidence: 0.97 },
      { text: 'Manufactured: 2025-01-15', box: pxBox(58, 327, 560, 54, 900, 765), confidence: 0.99 },
      { text: 'Use by: 2024-06-15', box: pxBox(58, 413, 430, 54, 900, 765), confidence: 0.98 },
      { text: 'Batch: K432', box: pxBox(58, 499, 270, 52, 900, 765), confidence: 0.98 },
      { text: 'Country of origin: India', box: pxBox(58, 585, 520, 54, 900, 765), confidence: 0.99 },
    ],
  },
  'conflict.png': {
    lines: [{ text: 'MRP: Rs. 45.00', box: pxBox(58, 156, 360, 56, 900, 308), confidence: 0.98 }],
  },
  'mixed.png': {
    lines: [
      { text: 'शुद्ध मात्रा: १२० ग्राम', box: pxBox(58, 156, 480, 62, 900, 464), confidence: 0.95 },
      { text: 'MRP: Rs. 40.00', box: pxBox(58, 234, 360, 56, 900, 464), confidence: 0.97 },
      { text: 'मूल देश: भारत', box: pxBox(58, 312, 310, 60, 900, 464), confidence: 0.95 },
    ],
  },
  'mixed_line.png': {
    lines: [
      { text: 'शुद्ध मात्रा: 120 g', box: pxBox(58, 56, 400, 64, 920, 345), confidence: 0.96 },
      { text: 'MRP: Rs. 40.00', box: pxBox(58, 166, 360, 56, 920, 345), confidence: 0.98 },
    ],
  },
  'nutrition.png': {
    lines: [
      { text: 'Serving size: 25 g', box: pxBox(58, 156, 410, 54, 900, 854), confidence: 0.98 },
      { text: 'Nutrition per 100 g', box: pxBox(58, 234, 420, 54, 900, 854), confidence: 0.98 },
      { text: 'Energy: 530 kcal', box: pxBox(58, 312, 380, 54, 900, 854), confidence: 0.97 },
      { text: 'Protein: 7 g', box: pxBox(58, 390, 275, 54, 900, 854), confidence: 0.98 },
      { text: 'Sugars: 5 g', box: pxBox(58, 468, 270, 54, 900, 854), confidence: 0.97 },
      { text: 'Fat: 25 g', box: pxBox(58, 546, 220, 54, 900, 854), confidence: 0.98 },
      { text: 'Saturated fat: 10 g', box: pxBox(58, 624, 420, 54, 900, 854), confidence: 0.97 },
      { text: 'Sodium: 500 mg', box: pxBox(58, 702, 370, 54, 900, 854), confidence: 0.98 },
    ],
  },
  'crackers.jpg': {
    lines: [
      { text: 'Product: Cumin Crackers', box: pxBox(58, 32, 540, 48, 1100, 830), confidence: 0.98 },
      { text: 'Net wt: 250 g', box: pxBox(58, 100, 310, 48, 1100, 830), confidence: 0.98 },
      { text: 'MRP: INR 120.50', box: pxBox(58, 168, 360, 48, 1100, 830), confidence: 0.98 },
      { text: 'Manufactured: 2026-08-19', box: pxBox(58, 236, 560, 48, 1100, 830), confidence: 0.98 },
      { text: 'Use by: 2027-08-19', box: pxBox(58, 304, 430, 48, 1100, 830), confidence: 0.98 },
      { text: 'Lot: B812', box: pxBox(58, 372, 210, 48, 1100, 830), confidence: 0.98 },
      { text: 'Manufactured by: Demo Foods', box: pxBox(58, 440, 620, 48, 1100, 830), confidence: 0.97 },
      { text: 'Address: 5 Model Street, Delhi', box: pxBox(58, 508, 660, 48, 1100, 830), confidence: 0.96 },
      { text: 'Consumer care: care@example.invalid', box: pxBox(58, 576, 820, 48, 1100, 830), confidence: 0.96 },
      { text: 'Ingredients: Wheat, cumin', box: pxBox(58, 644, 560, 48, 1100, 830), confidence: 0.97 },
      { text: 'FSSAI Lic. No. 00000000000000', box: pxBox(58, 712, 680, 48, 1100, 830), confidence: 0.97 },
    ],
  },
  'mismatch.png': {
    lines: [],
    codes: [{ format: 'QRCode', code: 'https://id.gs1.org/01/09506000134352', box: pxBox(280, 150, 340, 340, 900, 583) }],
  },
  'unknown.png': {
    lines: [],
    codes: [{ format: 'QRCode', code: 'https://example.invalid/sample', box: pxBox(280, 150, 340, 340, 900, 583) }],
  },
  'ean.png': {
    lines: [],
    codes: [{ format: 'EAN-13', code: '9506000134352', box: pxBox(20, 20, 412, 192, 452, 232) }],
  },
  'blank.png': { lines: [] },
}

const sampleHashes = new Map<string, string>()

export function initSampleHashes(samplesDir = path.resolve('samples')) {
  if (!fs.existsSync(samplesDir)) return
  for (const name of Object.keys(SAMPLE_SPECS)) {
    const filePath = path.join(samplesDir, name)
    if (fs.existsSync(filePath)) {
      const hash = crypto.createHash('sha256').update(fs.readFileSync(filePath)).digest('hex')
      sampleHashes.set(hash, name)
    }
  }
}

export function isValidImage(buf: Buffer): { ok: true; mediaType: string } | { ok: false; error: string } {
  const maxBytes = Number(process.env.MAX_IMAGE_BYTES || 10485760)
  if (!buf.length) return { ok: false, error: 'Empty image file.' }
  if (buf.length > maxBytes) return { ok: false, error: `Choose a file no larger than ${Math.round(maxBytes / 1048576)} MiB.` }
  const isPng = buf.length >= 8 && buf.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]))
  const isJpeg = buf.length >= 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff
  if (!isPng && !isJpeg) return { ok: false, error: 'Upload a valid PNG or JPEG image.' }
  return { ok: true, mediaType: isPng ? 'image/png' : 'image/jpeg' }
}

export function validGtin(code: string): boolean {
  if (!/^(?:[0-9]{8}|[0-9]{12,14})$/.test(code)) return false
  let sum = 0
  for (let i = 0; i < code.length; i++) {
    const digit = Number(code[code.length - 1 - i])
    sum += digit * (i % 2 === 0 ? 1 : 3)
  }
  return sum % 10 === 0
}

function identifyCode(text: string, fmt: string): [string | null, boolean | null] {
  const lengths = new Map([['EAN-13',13], ['EAN-8',8], ['UPC-A',12]])
  if (lengths.has(fmt) && text.length !== lengths.get(fmt)) return [null, false]
  if (/^(?:[0-9]{8}|[0-9]{12,14})$/.test(text) || ['EAN-13', 'EAN-8', 'UPC-A'].includes(fmt)) {
    return [text, validGtin(text)]
  }
  const match = text.match(/^https:\/\/id\.gs1\.org\/01\/([0-9]{14})(?:[/?].*)?$/)
  if (match) return [match[1], validGtin(match[1])]
  return [null, text.startsWith('https://id.gs1.org/01/') ? false : null]
}

export function recognize(data: Buffer, imageId: string, _filename = ''): OcrResult {
  const hash = crypto.createHash('sha256').update(data).digest('hex')
  // A client-supplied filename is not evidence that an upload is a known fixture.
  // Only exact sample bytes may receive the predefined demonstration readings.
  const matchedName = sampleHashes.get(hash) ?? null
  const spec = matchedName ? SAMPLE_SPECS[matchedName] : null
  if (!spec) {
    return { engine: 'node-preview-stub', lines: [], codes: [] }
  }
  const lines: RegionItem[] = spec.lines.map((l) => ({
    id: uid(),
    image_id: imageId,
    text: l.text,
    box: l.box,
    confidence: l.confidence,
  }))
  const codes: OcrCode[] = (spec.codes ?? []).map((c) => {
    const [gtin, valid] = identifyCode(c.code, c.format)
    return { image_id: imageId, box: c.box, format: c.format, code: c.code, gtin, valid }
  })
  return { engine: matchedName ? 'sample-fixture-ocr' : 'node-preview-stub', lines, codes }
}

const DEVA_DIGITS: Record<string, string> = {
  '०': '0', '१': '1', '२': '2', '३': '3', '४': '4', '५': '5', '६': '6', '७': '7', '८': '8', '९': '9',
}
const toAsciiDigits = (s: string) => s.replace(/[०-९]/g, (c) => DEVA_DIGITS[c] ?? c)

const UNITS_MAP: Record<string, string> = {
  g: 'g', gm: 'g', gms: 'g', gram: 'g', grams: 'g', ग्राम: 'g',
  kg: 'kg', kgs: 'kg', kilogram: 'kg', kilograms: 'kg', किग्रा: 'kg', 'कि.ग्रा': 'kg', किलोग्राम: 'kg',
  l: 'L', ltr: 'L', litre: 'L', litres: 'L', liter: 'L', लीटर: 'L',
  ml: 'mL', millilitres: 'mL', मिली: 'mL',
  cl: 'cL', mg: 'mg', mm: 'mm', cm: 'cm', m: 'm',
  count: 'count', nos: 'count', pcs: 'count', pieces: 'count',
}

const TITLES: Record<string, string> = {
  mrp: 'MRP',
  fssai: 'FSSAI licence text',
  origin: 'Country of origin',
  use_by: 'Use by',
  batch: 'Batch or lot',
}

const DATE_KEYS = new Set(['manufacture_date', 'packing_date', 'import_date', 'best_before', 'use_by'])
const LABEL_PATTERNS: Array<[string, RegExp]> = [
  ['product_name', /(?:product|common|commodity)\s+name|name of (?:the )?(?:product|commodity)|product(?=\s*:)|उत्पाद का नाम/giu],
  ['net_quantity', /net\s*(?:wt|weight|qty|quantity|vol(?:ume)?|contents?)\.?|शुद्ध\s*(?:मात्रा|वजन|भार)/giu],
  ['mrp', /m\.?\s*r\.?\s*p\.?|maximum retail price|अधिकतम खुदरा मूल्य|एम\.?आर\.?पी\.?/giu],
  ['unit_price', /unit (?:sale )?price|price per unit|इकाई मूल्य/giu],
  ['manufacturer_address', /manufacturer(?:'s)? address/giu],
  ['packer_address', /packer(?:'s)? address/giu],
  ['importer_address', /importer(?:'s)? address/giu],
  ['manufacturer', /(?:manufactured|mfd\.?|mfg\.?) by|^manufacturer|manufacturer(?=\s*:)|निर्माता/giu],
  ['packer', /packed by|^packer|packer(?=\s*:)/giu],
  ['importer', /imported by|^importer|importer(?=\s*:)/giu],
  ['manufacture_date', /(?:date of )?(?:manufacture[d]?|mfg\.?|mfd\.?)(?: (?:date|on))?|निर्माण तिथि/giu],
  ['packing_date', /date of packing|packed(?: on)?|pkd\.?|packing date/giu],
  ['import_date', /date of import|imported(?: on)?|import date/giu],
  ['best_before', /best[ -]before|best by/giu],
  ['use_by', /use[ -]by|expiry(?: date)?|expires(?: on)?|exp\.?|उपयोग की अंतिम तिथि/giu],
  ['batch', /(?:batch(?:\/lot)?|lot)(?: (?:number|no\.?|code))?|बैच नंबर/giu],
  ['origin', /country of origin|made in|मूल देश/giu],
  ['consumer_contact', /consumer (?:care|contact|help(?:line)?)|customer care|helpline|e-?mail|tel|phone/giu],
  ['ingredients', /ingredients?|सामग्री/giu],
  ['fssai', /fssai(?: lic(?:en[sc]e)?\.?)?(?: no\.?)?/giu],
]

const CURRENCY_RE = /(?:₹|rs\.?|inr|रु\.?)/i
const NUM_PART = '-?(?:[0-9]{1,18}|[0-9]{1,3}(?:,[0-9]{2}){0,6},[0-9]{3}|[0-9]{1,3}(?:,[0-9]{3}){1,5})(?:\\.[0-9]{1,9})?'
const PRICE_RE = new RegExp(`^(?:₹|rs\\.?|inr|रु\\.?)?\\s*(${NUM_PART})(?:\\s*(?:₹|rs\\.?|inr|रु\\.?))?(?:\\s*/-)?$`, 'i')
const UNIT_PRICE_RE = new RegExp(`^(?:₹|rs\\.?|inr|रु\\.?)?\\s*(${NUM_PART})\\s*(?:/|per)\\s*(?:1\\s*)?(\\S+)$`, 'i')
const QTY_RE = new RegExp(`^(${NUM_PART})\\s*(\\S+)\\.?$`)

function normalizeField(key: string, rawVal: string): [string, string, string, string] {
  const literal = toAsciiDigits(rawVal)
  if (DATE_KEYS.has(key)) {
    if ((key === 'best_before' || key === 'use_by') && /^[0-9]+\s*(?:days?|months?|weeks?|years?)\b/i.test(literal)) {
      return ['shelf_life', literal, '', '']
    }
    const ymd = literal.match(/^([0-9]{4})([-/.])([0-9]{1,2})\2([0-9]{1,2})$/)
    if (ymd) {
      const iso = `${ymd[1]}-${ymd[3].padStart(2, '0')}-${ymd[4].padStart(2, '0')}`
      const d = new Date(iso + 'T00:00:00Z')
      if (!Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === iso) return [key, iso, '', '']
    }
    return [key, '', '', 'Confirm the full calendar date and date convention.']
  }
  if (key === 'net_quantity') {
    const m = literal.match(QTY_RE)
    const unit = m ? UNITS_MAP[m[2].toLowerCase().replace(/\.$/, '')] : undefined
    if (m && unit) return [key, m[1].replace(/,/g, ''), unit, '']
    return [key, '', '', 'Confirm the quantity digits and unit on the pack.']
  }
  if (key === 'mrp' || key === 'unit_price') {
    const cleaned = literal.replace(/\(?\s*(?:incl(?:usive)?\.?\s*(?:of )?(?:all )?taxes)\s*\)?/gi, '').replace(/^[ :]+|[ :]+$/g, '')
    const m = cleaned.match(key === 'mrp' ? PRICE_RE : UNIT_PRICE_RE)
    if (m) {
      const amount = m[1].replace(/,/g, '')
      if (key === 'mrp') {
        if (!CURRENCY_RE.test(literal)) return [key, amount, '', 'Confirm the currency against the printed MRP.']
        return [key, amount, 'INR', '']
      }
      const unit = UNITS_MAP[m[2].toLowerCase().replace(/\.$/, '')]
      if (unit && CURRENCY_RE.test(literal)) return [key, amount, `INR/${unit}`, '']
    }
    return [key, '', '', 'Check the printed price, currency and unit.']
  }
  if (key === 'batch' && !/^[\w./-]+$/.test(literal)) {
    return [key, '', '', 'Confirm the batch or lot identifier.']
  }
  return [key, rawVal, '', rawVal ? '' : 'Capture a readable value.']
}

function makeCandidate(key: string, val: string, region: RegionItem): FieldItem {
  const [nKey, value, unit, issue] = normalizeField(key, val)
  const label = TITLES[nKey] ?? (nKey.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase()))
  return {
    key: nKey,
    label,
    raw: region.text,
    value,
    unit,
    confidence: region.confidence,
    region_ids: [region.id],
    source: 'ocr',
    issue,
  }
}

export function extractFields(results: OcrResult[]): FieldItem[] {
  const candidates: FieldItem[] = []
  for (const result of results) {
    let entity: string | null = null
    for (const line of result.lines) {
      const raw = line.text
      const matches: Array<{ key: string; start: number; end: number }> = []
      for (const [key, pattern] of LABEL_PATTERNS) {
        const re = new RegExp(pattern.source, pattern.flags)
        let m: RegExpExecArray | null
        while ((m = re.exec(raw)) !== null) {
          if (matches.some((x) => m!.index < x.end && m!.index + m![0].length > x.start)) continue
          matches.push({ key, start: m.index, end: m.index + m[0].length })
        }
      }
      matches.sort((a, b) => a.start - b.start)
      if (matches.length === 0) {
        if (entity && /(?:^address\b|\b(?:road|street|lane|avenue|plot|sector|district|pin|city|nagar)\b|\b[0-9]{6}\b)/i.test(raw)) {
          candidates.push(makeCandidate(entity + '_address', raw.replace(/^address\s*:?\s*/i, ''), line))
        }
        entity = null
        continue
      }
      entity = null
      matches.forEach((m, idx) => {
        const end = idx + 1 < matches.length ? matches[idx + 1].start : raw.length
        let value = raw.slice(m.end, end).replace(/^[ \t:|#;]+|[ \t:|#;]+$/g, '')
        if (idx + 1 < matches.length) value = value.replace(/,$/, '')
        if (['manufacturer', 'packer', 'importer'].includes(m.key)) {
          const pieces = value.split(/(?:\s+address\s*:?\s*|,\s*(?=\d|plot\b|sector\b))/i)
          value = pieces[0].replace(/^[, ]+|[, ]+$/g, '')
          if (pieces.length > 1) candidates.push(makeCandidate(m.key + '_address', pieces[1], line))
          else entity = m.key
        }
        candidates.push(makeCandidate(m.key, value, line))
      })
    }
  }

  const grouped = new Map<string, FieldItem>()
  for (const item of candidates) {
    let norm = item.unit && item.value ? String(Number(item.value)) : (item.value || item.raw).toLowerCase()
    let unitDim = item.unit
    if (item.key === 'net_quantity' && item.unit) {
      const dims: Record<string, [string, number]> = {
        g: ['mass', 1], kg: ['mass', 1000], mg: ['mass', 0.001],
        L: ['volume', 1000], mL: ['volume', 1], cL: ['volume', 10],
        m: ['length', 1000], cm: ['length', 10], mm: ['length', 1], count: ['count', 1],
      }
      const d = dims[item.unit]
      if (d) {
        norm = String(Number(item.value) * d[1])
        unitDim = d[0]
      }
    }
    const id = `${item.key}|${norm}|${unitDim}|${item.issue}`
    const existing = grouped.get(id)
    if (existing) {
      for (const rid of item.region_ids) {
        if (!existing.region_ids.includes(rid)) existing.region_ids.push(rid)
      }
      existing.confidence =
        existing.confidence === null || item.confidence === null
          ? null
          : Math.min(existing.confidence, item.confidence)
    } else {
      grouped.set(id, { ...item, region_ids: [...item.region_ids] })
    }
  }
  const values = Array.from(grouped.values())
  const counts = new Map<string, number>()
  for (const item of values) counts.set(item.key, (counts.get(item.key) ?? 0) + 1)
  for (const item of values) {
    if ((counts.get(item.key) ?? 0) > 1) {
      item.issue = `Conflicting readings. Compare panels and confirm they belong to one product. ${item.issue}`.trim()
    }
  }
  return values
}

export function compareCodes(results: OcrResult[], fields: FieldItem[]) {
  const comparisons: Array<Record<string, unknown>> = []
  for (const result of results) {
    for (const raw of result.codes) {
      const [code, valid] = identifyCode(raw.code, raw.format)
      const item = code && valid ? CATALOGUE[code.padStart(14, '0')] : undefined
      const record: Record<string, unknown> = {
        ...raw,
        gtin: code,
        identity: 'Unverified',
        valid,
        source: null,
        retrieved_at: null,
        details: 'Readable code. No matching local catalogue entry. Identity is unverified.',
      }
      if (valid === false) {
        record.details = 'Invalid GTIN format or check digit. Recapture and confirm with supplier.'
      }
      if (item) {
        const found: string[] = []
        const mismatches: string[] = []
        const evidence: string[] = []
        for (const key of ['product_name', 'net_quantity'] as const) {
          const data = fields.filter((f) => f.key === key)
          if (data.length !== 1 || data[0].issue || !Number.isFinite(data[0].confidence) || (data[0].confidence ?? 0) > 1 || (data[0].confidence ?? 0) < 0.85) continue
          const field = data[0]
          let same = false
          let comp = ''
          if (key === 'net_quantity') {
            const factor = { mg: 0.001, g: 1, kg: 1000 }[field.unit]
            if (factor === undefined || !/^[0-9]+(?:\.[0-9]+)?$/.test(field.value)) continue
            same = Number(field.value) * factor === Number(item[key])
            comp = `${item[key]} ${item.unit} vs ${field.value} ${field.unit}`
          } else {
            same = item[key].toLowerCase() === field.value.toLowerCase()
            comp = `${item[key]} vs ${field.value}`
          }
          found.push(`${key.replace('_', ' ')} (${comp})`)
          evidence.push(...field.region_ids)
          if (!same) mismatches.push(key)
        }
        if (mismatches.length > 0) record.identity = 'Discrepancy'
        else if (found.length === 2) record.identity = 'Matched in demo catalogue'
        const note = found.length ? found.join(', ') : 'insufficient reliable printed declarations'
        record.source = 'Local synthetic catalogue v1'
        record.catalogue = item
        record.region_ids = evidence
        record.retrieved_at = new Date().toISOString()
        record.details = `Demo catalogue vs print — ${note}. Product identity remains unverified.`
      }
      comparisons.push(record)
    }
  }
  return comparisons
}

export function parseNutrition(regions: RegionItem[], threshold = 0.85) {
  const num = '(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\\.[0-9]+)?'
  const portionRe = new RegExp(`(${num})\\s*(g(?:rams?)?|ml|millilit(?:re|er)s?)\\b`, 'i')
  const servingRe = /\bserv(?:ing|e)\s*(?:size|of)\b|\bsize\s+of\s+serving\b/i
  const basisRe = new RegExp(`\\bper\\s+(?:(${num})\\s*(g(?:rams?)?|ml|millilit(?:re|er)s?)\\b|(?:one\\s+|1\\s+)?serv(?:ing|e)\\b)`, 'gi')
  const names: Array<[string, string, RegExp]> = [
    ['energy', 'Energy', /^[\s•*\-:|]*energy\b(.*)$/i],
    ['protein', 'Protein', /^[\s•*\-:|]*proteins?\b(.*)$/i],
    ['sugars', 'Sugars', /^[\s•*\-:|]*(?:total\s+)?sugars?\b(.*)$/i],
    ['fat', 'Fat', /^[\s•*\-:|]*(?:total\s+)?fat\b(.*)$/i],
    ['saturated_fat', 'Saturated fat', /^[\s•*\-:|]*(?:of\s+which\s+)?saturat(?:ed\s+fat(?:ty\s+acids?)?|es)\b(.*)$/i],
    ['sodium', 'Sodium', /^[\s•*\-:|]*sodium\b(.*)$/i],
  ]
  const measureRe = new RegExp(`^[\\s:|]*(?:\\(\\s*(kcal|kj|mg|g)\\s*\\)\\s*[:|]?\\s*)?(${num})\\s*(kcal|kj|mg|g)?\\s*[|*]*$`, 'i')
  const unitCase: Record<string, string> = { kcal: 'kcal', kj: 'kJ', mg: 'mg', g: 'g' }
  const makeCand = (region: RegionItem, value: string, unit: string) => {
    const score = region.confidence
    let issue = ''
    if (!value || value.length > 12) issue = 'The value or unit is unclear. Check the printed line.'
    else if (score === null || score < threshold || score > 1) issue = 'Check the original. OCR confidence is low or unavailable.'
    return { region, value, unit, issue }
  }
  const merge = (label: string, cands: Array<ReturnType<typeof makeCand>>) => {
    if (!cands.length) return { label, value: null as string | null, unit: null as string | null, candidates: cands, issue: 'No readable line found.' }
    const uniq = new Set(cands.map((c) => `${c.value}|${c.unit}`))
    if (uniq.size > 1) return { label, value: null, unit: null, candidates: cands, issue: 'Different readings found. Check all panels.' }
    return { label, value: cands[0].value || null, unit: cands[0].unit || null, candidates: cands, issue: cands.find((c) => c.issue)?.issue ?? '' }
  }

  const serving: Array<ReturnType<typeof makeCand>> = []
  const bases: Array<ReturnType<typeof makeCand>> = []
  const found: Record<string, Array<ReturnType<typeof makeCand>>> = { energy: [], protein: [], sugars: [], fat: [], saturated_fat: [], sodium: [] }

  for (const region of regions) {
    const text = region.text.trim()
    if (servingRe.test(text)) {
      const m = text.split(/\bper\b/i)[0].match(portionRe)
      serving.push(makeCand(region, m ? m[1].replace(/,/g, '') : '', m ? (m[2].toLowerCase().startsWith('g') ? 'g' : 'mL') : ''))
    }
    if (!/₹|\b(?:rs|inr|price|mrp)\b/i.test(text)) {
      const re = new RegExp(basisRe.source, basisRe.flags)
      let bm: RegExpExecArray | null
      while ((bm = re.exec(text)) !== null) {
        if (bm[1]) {
          bases.push(makeCand(region, bm[1].replace(/,/g, ''), bm[2].toLowerCase().startsWith('g') ? 'g' : 'mL'))
        } else {
          bases.push(makeCand(region, 'serving', ''))
        }
      }
    }
    for (const [key, , pat] of names) {
      const m = text.match(pat)
      if (!m) continue
      const rm = m[1].match(measureRe)
      const allowed = key === 'energy' ? ['kcal', 'kJ'] : ['g', 'mg']
      let val = '', unit = ''
      if (rm) {
        const units = Array.from(new Set([rm[1], rm[3]].filter(Boolean).map((u) => unitCase[u.toLowerCase()])))
        if (units.length === 1 && allowed.includes(units[0])) {
          val = rm[2].replace(/,/g, '')
          unit = units[0]
        }
      }
      found[key].push(makeCand(region, val, unit))
      break
    }
  }

  const servingInfo = merge('Serving size', serving)
  const basisInfo = merge('Printed basis', bases)
  const portion = basisInfo.value === 'serving' ? servingInfo : basisInfo
  let issue = ''
  if (basisInfo.issue) issue = 'A single clear printed basis is required.'
  else if (portion.issue || !portion.value || Number(portion.value) <= 0) issue = 'The printed serving size or basis is missing, unclear or zero.'
  const denominator = issue ? null : `100 ${portion.unit}`
  const basisImages = new Set(bases.map((b) => b.region.image_id))
  const nutrients = names.map(([key, label]) => {
    const row = merge(label, found[key])
    let normalized: string | null = null
    let calculation: string | null = null
    if (!issue && !row.issue && row.value && portion.value) {
      if (row.candidates.some((c) => !basisImages.has(c.region.image_id))) {
        row.issue = 'Include the printed basis on the same panel.'
      } else {
        normalized = ((Number(row.value) * 100) / Number(portion.value)).toFixed(2)
        calculation = `${row.value} ${row.unit} × 100 ÷ ${portion.value} = ${normalized} ${row.unit} per ${denominator}`
      }
    }
    return { ...row, normalized, calculation }
  })
  return { serving: servingInfo, basis: basisInfo, per: denominator, issue, nutrients, threshold, score: null, rubric: null, parser_version: 'single-column-v1' }
}
