import crypto from 'node:crypto'

export const DISCLAIMER =
  'Preliminary screening of selected label declarations only. This report does not ' +
  'certify compliance, provide legal advice, impose penalties or replace an authorised review.'
export const WATERMARK = 'DEMO RULES — illustrative checks only'
export const SOURCE = 'LabelSure synthetic fixtures'
export const OUTCOMES = ['Pass', 'Fail', 'Warning', 'Unverified'] as const
export const UNITS = new Set(['g', 'kg', 'mg', 'L', 'mL', 'cL', 'count', 'cm', 'm', 'mm'])

export interface FieldItem {
  key: string
  label: string
  raw: string
  value: string
  unit: string
  confidence: number | null
  region_ids: string[]
  source: 'ocr' | 'reviewer'
  issue: string
}

export interface RegionItem {
  id: string
  image_id: string
  text: string
  box: [number, number, number, number]
  confidence: number | null
}

export interface RuleDef {
  id: string
  title: string
  operator: 'positive_quantity' | 'positive_mrp' | 'date_order'
  inputs: string[]
  severity: 'blocking' | 'advisory'
  source: string
  clause: string
  tests: string[]
  threshold: number | null
  category: string
  jurisdiction: string
  origin: '*' | 'domestic' | 'imported'
  effective_from: string
  effective_to: string
  exception: string
  reason: string
  correction: string
}

export interface Pack {
  version: number
  mode: 'demo'
  threshold: number
  rules: RuleDef[]
}

export interface OperatorSpec {
  id: string
  title: string
  inputs: string[]
  severity: 'blocking' | 'advisory'
  condition: string
  reason: string
  correction: string
  cases: Record<string, [string[], string]>
}

export const DEFINITIONS: Record<RuleDef['operator'], OperatorSpec> = {
  positive_quantity: {
    id: 'DEMO-QTY',
    title: 'Positive net quantity',
    inputs: ['net_quantity'],
    severity: 'blocking',
    condition: 'Net quantity > 0 in a recognised unit',
    reason: 'The printed net quantity is zero or negative.',
    correction: 'Check the declared quantity and unit against the pack specification.',
    cases: { '120 g': [['120'], 'Pass'], '0 g': [['0'], 'Fail'] },
  },
  positive_mrp: {
    id: 'DEMO-MRP',
    title: 'Positive MRP',
    inputs: ['mrp'],
    severity: 'blocking',
    condition: 'MRP > ₹0',
    reason: 'The printed MRP is zero or negative.',
    correction: 'Check the printed MRP in rupees against the intended retail price.',
    cases: { '₹40.00': [['40.00'], 'Pass'], '₹0.00': [['0.00'], 'Fail'] },
  },
  date_order: {
    id: 'DEMO-DATE',
    title: 'Date sequence',
    inputs: ['manufacture_date', 'use_by'],
    severity: 'advisory',
    condition: 'Use-by date on or after manufacture date',
    reason: 'The use-by date precedes the manufacture date.',
    correction: 'Compare both printed dates with production records and check the date format.',
    cases: {
      'Ordered dates': [['2026-01-02', '2026-04-02'], 'Pass'],
      'Reversed dates': [['2026-04-02', '2026-01-02'], 'Warning'],
    },
  },
}

function isIsoDate(value: string): boolean {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const parsed = new Date(value + 'T00:00:00Z')
  if (Number.isNaN(parsed.getTime())) return false
  return parsed.toISOString().slice(0, 10) === value
}

function fixedMeta(operator: RuleDef['operator']) {
  const spec = DEFINITIONS[operator]
  return {
    id: spec.id,
    operator,
    severity: spec.severity,
    inputs: [...spec.inputs],
    source: SOURCE,
    clause: spec.id,
    tests: [...Object.keys(spec.cases), 'Missing input', 'Missing evidence', 'Unknown confidence'],
  }
}

export function demoPack(version = 1): Pack {
  return {
    version,
    mode: 'demo',
    threshold: 0.85,
    rules: (Object.entries(DEFINITIONS) as [RuleDef['operator'], OperatorSpec][]).map(([operator, spec]) => ({
      ...fixedMeta(operator),
      title: spec.title,
      reason: spec.reason,
      correction: spec.correction,
      category: '*',
      origin: '*',
      jurisdiction: '*',
      exception: '',
      effective_from: '2000-01-01',
      effective_to: '',
      threshold: null,
    })),
  }
}

function validatePackSchema(raw: unknown): { ok: true; pack: Pack } | { ok: false; errors: string[] } {
  const errors: string[] = []
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    return { ok: false, errors: ['pack — Expected an object.'] }
  }
  const p = raw as Record<string, unknown>
  if (typeof p.version !== 'number' || !Number.isInteger(p.version) || p.version < 1) {
    errors.push('version — Must be an integer >= 1.')
  }
  if (p.mode !== 'demo') {
    errors.push('mode — Only "demo" mode is supported.')
  }
  if (typeof p.threshold !== 'number' || !Number.isFinite(p.threshold) || p.threshold < 0 || p.threshold > 1) {
    errors.push('threshold — Must be a number between 0 and 1.')
  }
  if (!Array.isArray(p.rules) || p.rules.length < 1 || p.rules.length > Object.keys(DEFINITIONS).length) {
    errors.push(`rules — Provide between 1 and ${Object.keys(DEFINITIONS).length} rules.`)
    return { ok: false, errors }
  }

  const seenIds = new Set<string>()
  const normalizedRules: RuleDef[] = []

  p.rules.forEach((item, idx) => {
    const prefix = `rules.${idx}`
    if (!item || typeof item !== 'object' || Array.isArray(item)) {
      errors.push(`${prefix} — Expected an object.`)
      return
    }
    const r = item as Record<string, unknown>
    const op = r.operator
    if (typeof op !== 'string' || !Object.hasOwn(DEFINITIONS, op)) {
      errors.push(`${prefix}.operator — Unsupported operator.`)
      return
    }
    const fixed = fixedMeta(op as RuleDef['operator'])
    for (const [k, expected] of Object.entries(fixed)) {
      const actual = r[k]
      if (JSON.stringify(actual) !== JSON.stringify(expected)) {
        errors.push(`${prefix}.${k} — Use the registered ${k} for ${op}.`)
      }
    }
    if (typeof r.id === 'string') {
      if (seenIds.has(r.id)) errors.push(`${prefix}.id — Each rule ID must be unique.`)
      seenIds.add(r.id)
    }
    for (const k of ['title', 'category', 'jurisdiction', 'reason', 'correction'] as const) {
      const v = r[k]
      const maxLen = k === 'reason' || k === 'correction' ? 500 : 120
      if (typeof v !== 'string' || !v.trim() || v.trim().length > maxLen) {
        errors.push(`${prefix}.${k} — Must be 1–${maxLen} characters.`)
      }
    }
    if (r.origin !== '*' && r.origin !== 'domestic' && r.origin !== 'imported') {
      errors.push(`${prefix}.origin — Must be "*", "domestic", or "imported".`)
    }
    if (
      r.threshold !== null &&
      (typeof r.threshold !== 'number' || !Number.isFinite(r.threshold) || r.threshold < 0 || r.threshold > 1)
    ) {
      errors.push(`${prefix}.threshold — Must be null or a number between 0 and 1.`)
    }
    if (typeof r.effective_from !== 'string' || !isIsoDate(r.effective_from)) {
      errors.push(`${prefix}.effective_from — Use YYYY-MM-DD.`)
    }
    if (typeof r.effective_to !== 'string' || (r.effective_to !== '' && !isIsoDate(r.effective_to))) {
      errors.push(`${prefix}.effective_to — Use YYYY-MM-DD or leave empty.`)
    } else if (
      typeof r.effective_from === 'string' &&
      isIsoDate(r.effective_from) &&
      r.effective_to &&
      r.effective_to < r.effective_from
    ) {
      errors.push(`${prefix}.effective_to — The effective period ends before it starts.`)
    }
    if (typeof r.exception !== 'string' || r.exception.length > 120) {
      errors.push(`${prefix}.exception — Must be up to 120 characters.`)
    }
    if (errors.length === 0) {
      normalizedRules.push({
        id: (r.id as string).trim(),
        title: (r.title as string).trim(),
        operator: op as RuleDef['operator'],
        inputs: [...fixed.inputs],
        severity: fixed.severity,
        source: fixed.source,
        clause: fixed.clause,
        tests: [...fixed.tests],
        threshold: r.threshold as number | null,
        category: (r.category as string).trim(),
        jurisdiction: (r.jurisdiction as string).trim(),
        origin: r.origin as RuleDef['origin'],
        effective_from: r.effective_from as string,
        effective_to: r.effective_to as string,
        exception: (r.exception as string).trim(),
        reason: (r.reason as string).trim(),
        correction: (r.correction as string).trim(),
      })
    }
  })

  if (errors.length > 0) return { ok: false, errors }
  return {
    ok: true,
    pack: {
      version: p.version as number,
      mode: 'demo',
      threshold: p.threshold as number,
      rules: normalizedRules,
    },
  }
}

function selectRule(rule: RuleDef, context: Record<string, unknown>): ['selected' | 'excluded' | 'unresolved', string] {
  const basis: string[] = []
  const needed: string[] = []
  for (const key of ['category', 'origin', 'jurisdiction'] as const) {
    const predicate = rule[key].toLowerCase()
    if (predicate === '*') continue
    const actual = String(context[key] ?? '').trim().toLowerCase()
    if (actual === '' || actual === 'unknown') {
      needed.push(key)
    } else if (actual !== predicate) {
      return ['excluded', `Applies to ${key} ${rule[key]} only.`]
    } else {
      basis.push(`${key} ${rule[key]}`)
    }
  }
  const dateStr = String(context.date ?? '')
  if (!isIsoDate(dateStr)) {
    needed.push('effective date')
  } else {
    if (dateStr < rule.effective_from || (rule.effective_to && dateStr > rule.effective_to)) {
      return ['excluded', `Outside the effective period for ${dateStr}.`]
    }
    basis.push(`active on ${dateStr}`)
  }
  if (rule.exception) {
    const recorded = String(context.exception ?? 'unknown').trim().toLowerCase()
    if (recorded === 'unknown') {
      needed.push('exception')
    } else if (recorded === rule.exception.toLowerCase()) {
      return ['excluded', `Recorded exception matches ${rule.exception}.`]
    } else {
      basis.push(`exception ${rule.exception} does not apply`)
    }
  }
  if (needed.length > 0) {
    return ['unresolved', `Context needed for ${needed.join(', ')}.`]
  }
  const text = basis.join(', ')
  return ['selected', text.charAt(0).toUpperCase() + text.slice(1) + '.']
}

function matchesOperator(operator: RuleDef['operator'], byKey: Record<string, FieldItem>): boolean | null {
  if (operator === 'date_order') {
    const useBy = byKey.use_by?.value
    const mfg = byKey.manufacture_date?.value
    if (!useBy || !mfg || !isIsoDate(useBy) || !isIsoDate(mfg)) return null
    return useBy >= mfg
  }
  const key = operator === 'positive_mrp' ? 'mrp' : 'net_quantity'
  const field = byKey[key]
  if (!field) return null
  if (key === 'mrp' ? field.unit !== 'INR' : !UNITS.has(field.unit)) return null
  if (typeof field.value !== 'string' || !/^[+-]?[0-9]+(?:\.[0-9]+)?$/.test(field.value)) return null
  return Number(field.value) > 0
}

function checkRule(
  rule: RuleDef,
  threshold: number,
  fields: FieldItem[],
  regionIndex: Map<string, unknown>,
  basis: string,
  unresolved: boolean,
) {
  const inputs = fields.filter((f) => rule.inputs.includes(f.key))
  const regionIds: string[] = []
  for (const f of inputs) {
    for (const rid of f.region_ids) {
      if (regionIndex.has(rid) && !regionIds.includes(rid)) regionIds.push(rid)
    }
  }
  const scores = inputs.filter((f) => f.source !== 'reviewer').map((f) => f.confidence)
  const confidence: number | null =
    scores.length > 0 && scores.every((s) => typeof s === 'number') ? Math.min(...(scores as number[])) : null

  const result = {
    id: rule.id,
    title: rule.title,
    inputs,
    source: rule.source,
    clause: rule.clause,
    severity: rule.severity,
    threshold,
    region_ids: regionIds,
    confidence,
    condition: DEFINITIONS[rule.operator].condition,
    applicability: basis,
    outcome: 'Unverified' as 'Pass' | 'Fail' | 'Warning' | 'Unverified',
    reason: basis,
    correction: 'Confirm the product context and start a linked rescan.',
  }
  if (unresolved) return result

  const byKey: Record<string, FieldItem> = {}
  const problems: string[] = []
  for (const key of rule.inputs) {
    const candidates = inputs.filter((f) => f.key === key)
    const label = key === 'mrp' ? 'MRP' : key === 'use_by' ? 'use-by date' : key.replace(/_/g, ' ')
    if (candidates.length === 0) {
      result.confidence = null
      problems.push(`No readable ${label} was found in the supplied panels.`)
      continue
    }
    if (candidates.length > 1) {
      problems.push(`Multiple ${label} candidates need comparison.`)
      continue
    }
    const candidate = candidates[0]
    byKey[key] = candidate
    const links = candidate.region_ids
    const score = candidate.confidence
    if (candidate.issue || !candidate.value) {
      problems.push(`Uncertain ${label}. ${candidate.issue || 'Value unavailable.'}`)
    } else if (!links.length || links.some((rid) => !regionIndex.has(rid))) {
      problems.push(`The ${label} lacks linked image evidence.`)
    } else if (candidate.source === 'reviewer') {
      continue
    } else if (score === null || score === undefined || !Number.isFinite(score) || score < 0 || score > 1) {
      problems.push(`OCR confidence for ${label} is unavailable.`)
    } else if (score < threshold) {
      problems.push(`OCR confidence for ${label} (${score}) is below ${threshold}.`)
    }
  }
  if (problems.length > 0) {
    result.reason = problems.join(' ')
    result.correction = 'Inspect the linked evidence or rescan the full declaration in even light.'
    return result
  }

  try {
    const matches = matchesOperator(rule.operator, byKey)
    if (matches === null) {
      result.reason = 'The input format, date or unit could not be verified.'
      result.correction = 'Verify the printed value with its unit or a full calendar date.'
    } else if (matches) {
      result.outcome = 'Pass'
      result.reason = `Evidence satisfies the check. ${result.condition}.`
      result.correction = 'No change suggested for this check.'
    } else {
      result.outcome = rule.severity === 'advisory' ? 'Warning' : 'Fail'
      result.reason = rule.reason
      result.correction = rule.correction
    }
  } catch {
    const ref = crypto.randomBytes(6).toString('hex')
    console.error('Rule evaluation failed', ref)
    result.reason = `The check could not run. Reference ${ref}.`
    result.correction = 'Request technical review with this reference.'
  }
  return result
}

export function evaluate(pack: Pack, fields: FieldItem[], context: Record<string, unknown>, regions: RegionItem[]) {
  const index = new Map<string, RegionItem>()
  for (const r of regions) index.set(r.id, r)
  const checks: ReturnType<typeof checkRule>[] = []
  const exclusions: Array<{ id: string; title: string; reason: string }> = []
  for (const rule of pack.rules) {
    try {
      const [selection, basis] = selectRule(rule, context)
      if (selection === 'excluded') {
        exclusions.push({ id: rule.id, title: rule.title, reason: basis })
        continue
      }
      const threshold = rule.threshold === null ? pack.threshold : rule.threshold
      checks.push({
        ...checkRule(rule, threshold, fields, index, basis, selection === 'unresolved'),
        version: pack.version,
        selection,
      } as ReturnType<typeof checkRule>)
    } catch {
      const ref = crypto.randomBytes(6).toString('hex')
      console.error('Rule evaluation failed', ref)
      checks.push({
        id: rule.id,
        title: rule.title,
        severity: rule.severity,
        source: rule.source,
        clause: rule.clause,
        inputs: [],
        region_ids: [],
        confidence: null,
        threshold: rule.threshold ?? pack.threshold,
        condition: DEFINITIONS[rule.operator]?.condition ?? 'Unavailable',
        applicability: 'Unresolved',
        outcome: 'Unverified',
        reason: 'Check unavailable. Reference ' + ref + '.',
        correction: 'Request technical review with this reference.',
      })
    }
  }

  const counts = { Pass: 0, Fail: 0, Warning: 0, Unverified: 0 }
  for (const c of checks) counts[c.outcome] += 1
  const order: Array<'Fail' | 'Unverified' | 'Warning' | 'Pass'> = ['Fail', 'Unverified', 'Warning', 'Pass']
  const outcome = order.find((s) => counts[s] > 0) ?? 'No applicable checks'

  return structuredClone({
    outcome,
    disclaimer: DISCLAIMER,
    watermark: WATERMARK,
    counts,
    needs_review: counts.Unverified > 0,
    checks,
    exclusions,
    coverage: {
      checked: checks.length - counts.Unverified,
      unresolved: counts.Unverified,
    },
    severity_counts: {
      blocking: checks.filter((c) => c.severity === 'blocking' && c.outcome !== 'Pass').length,
      advisory: checks.filter((c) => c.severity === 'advisory' && c.outcome !== 'Pass').length,
    },
  })
}

export function validatePack(raw: unknown, expectedVersion?: number) {
  const parsed = validatePackSchema(raw)
  if (!parsed.ok) {
    return { valid: false, errors: parsed.errors, fixtures: [] as Array<Record<string, unknown>>, pack: null }
  }
  const config = parsed.pack
  const fixtures: Array<{ name: string; expected: string; actual: string; passed: boolean }> = []
  for (const rule of config.rules) {
    const cases = DEFINITIONS[rule.operator].cases
    const firstCase = Object.values(cases)[0][0]
    const units: Record<string, string> = { mrp: 'INR', net_quantity: 'g' }
    const threshold = rule.threshold === null ? config.threshold : rule.threshold
    for (const name of rule.tests) {
      const [values, expected] = cases[name] ?? [firstCase, 'Unverified']
      const inputs: FieldItem[] = rule.inputs.map((key, idx) => ({
        key,
        label: key,
        value: values[idx],
        unit: units[key] ?? '',
        confidence: 1.0,
        region_ids: [key],
        raw: values[idx],
        source: 'ocr',
        issue: '',
      }))
      const index = new Map<string, unknown>(rule.inputs.map((k) => [k, { id: k }]))
      if (name === 'Missing input') inputs.pop()
      if (name === 'Missing evidence') index.clear()
      if (name === 'Unknown confidence' && inputs[0]) inputs[0].confidence = null
      const result = checkRule(rule, threshold, inputs, index, 'Operator fixture', false)
      const actual = result.outcome
      const passed = actual === expected && (actual === 'Unverified' || result.region_ids.length > 0)
      fixtures.push({ name: `${rule.id} · ${name}`, expected, actual, passed })
    }
  }
  const errors = fixtures.filter((f) => !f.passed).map((f) => `Fixture failed for ${f.name}.`)
  if (expectedVersion !== undefined && config.version !== expectedVersion) {
    errors.push('The pack must match the selected version.')
  }
  return { valid: errors.length === 0, errors, fixtures, pack: config }
}
