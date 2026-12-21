// Render the same immutable snapshot and private display pixels used by the UI.
import { renderSnapshotPdf } from './ocr.ts'

export function renderReportPdf(snapshot: Record<string, unknown>, images: Record<string, string>): Promise<Buffer> {
  return renderSnapshotPdf(snapshot, images)
}
