// Minimal pure-JavaScript PDF 1.4 writer for downloadable LabelSure screening reports.
function escapePdf(text: string): string {
  return text
    .replace(/₹/g, 'INR ')
    .replace(/[^\x20-\x7E]/g, ' ')
    .replace(/\\/g, '\\\\')
    .replace(/\(/g, '\\(')
    .replace(/\)/g, '\\)')
}

function wrap(text: string, maxChars = 88): string[] {
  const words = text.split(/\s+/).filter(Boolean)
  const out: string[] = []
  let cur = ''
  for (const w of words) {
    if ((cur + ' ' + w).trim().length <= maxChars) cur = (cur + ' ' + w).trim()
    else {
      if (cur) out.push(cur)
      cur = w.slice(0, maxChars)
    }
  }
  if (cur) out.push(cur)
  return out.length ? out : ['']
}

export function renderReportPdf(snapshot: Record<string, unknown>): Buffer {
  const lines: string[] = []
  const push = (text: string) => lines.push(...wrap(text, 88))
  push(`LabelSure Screening Report - ${String(snapshot.id ?? '')}`)
  push(`Product: ${String(snapshot.name ?? 'Untitled package')}`)
  push(`Watermark: ${String(snapshot.watermark ?? 'DEMO RULES - illustrative checks only')}`)
  push(`Outcome: ${String(snapshot.outcome ?? '')} | Rule set: v${String(snapshot.version ?? '')} | Completed: ${String(snapshot.completed_at ?? '')}`)
  push('')
  push('Disclaimer:')
  push(String(snapshot.disclaimer ?? ''))
  push('')
  const checks = Array.isArray(snapshot.checks) ? (snapshot.checks as Array<Record<string, unknown>>) : []
  push(`Checkpoints (${checks.length}):`)
  for (const c of checks) {
    push(`- [${String(c.outcome)}] ${String(c.id)} ${String(c.title)} (${String(c.severity)})`)
    push(`  ${String(c.reason ?? '')}`)
  }
  push('')
  const fields = Array.isArray(snapshot.fields) ? (snapshot.fields as Array<Record<string, unknown>>) : []
  push(`Extracted fields (${fields.length}):`)
  for (const f of fields) {
    const val = f.unit === 'INR' ? `INR ${String(f.value)}` : [f.value, f.unit].filter(Boolean).join(' ')
    push(`- ${String(f.label)}: ${val || 'Unreadable'} (raw: ${String(f.raw ?? '')})`)
  }

  const perPage = 48
  const pages: string[][] = []
  for (let i = 0; i < lines.length; i += perPage) pages.push(lines.slice(i, i + perPage))
  if (pages.length === 0) pages.push(['LabelSure Screening Report'])

  const objects: string[] = []
  const addObj = (body: string) => {
    objects.push(body)
    return objects.length
  }

  const fontId = addObj('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
  const pageIds: number[] = []
  for (const pageLines of pages) {
    const commands = ['BT', '/F1 10 Tf', '48 756 Td', '14 TL']
    for (const ln of pageLines) {
      commands.push(`(${escapePdf(ln)}) Tj`, 'T*')
    }
    commands.push('ET')
    const stream = commands.join('\n')
    const contentId = addObj(`<< /Length ${Buffer.byteLength(stream, 'utf8')} >>\nstream\n${stream}\nendstream`)
    const pageId = addObj(
      `<< /Type /Page /Parent PAGES_REF /MediaBox [0 0 612 792] /Resources << /Font << /F1 ${fontId} 0 R >> >> /Contents ${contentId} 0 R >>`,
    )
    pageIds.push(pageId)
  }
  const pagesId = addObj(`<< /Type /Pages /Kids [${pageIds.map((id) => `${id} 0 R`).join(' ')}] /Count ${pageIds.length} >>`)
  for (const pid of pageIds) {
    objects[pid - 1] = objects[pid - 1].replace('PAGES_REF', `${pagesId} 0 R`)
  }
  const catalogId = addObj(`<< /Type /Catalog /Pages ${pagesId} 0 R >>`)

  let pdf = '%PDF-1.4\n'
  const offsets: number[] = [0]
  objects.forEach((body, idx) => {
    offsets.push(Buffer.byteLength(pdf, 'utf8'))
    pdf += `${idx + 1} 0 obj\n${body}\nendobj\n`
  })
  const xrefPos = Buffer.byteLength(pdf, 'utf8')
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`
  for (let i = 1; i <= objects.length; i++) {
    pdf += `${String(offsets[i]).padStart(10, '0')} 00000 n \n`
  }
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root ${catalogId} 0 R >>\nstartxref\n${xrefPos}\n%%EOF\n`
  return Buffer.from(pdf, 'utf8')
}
