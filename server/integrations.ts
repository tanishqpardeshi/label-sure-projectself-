import type { Pack } from './engine.ts'

export interface Providers {
  legal: (scope: { jurisdiction: string; category: string; date: string }) =>
    Promise<{ pack: Pack; approvalId: string; sources: string[] }>
  product: (gtin: string) => Promise<{ name: string; quantity: string; source: string; retrievedAt: string } | null>
  marketplace: (listingId: string) => Promise<{ discrepancies: string[]; retrievedAt: string }>
  nutrition: (nutrients: Readonly<Record<string, { amount: string; unit: string }>>) =>
    Promise<{ score: number; rubricVersion: string } | null>
  scale: (instrumentId: string) => Promise<{ gross: string; tare: string; unit: 'g' | 'kg'; calibratedUntil: string; timestamp: string }>
}

const flags = {
  legal: 'ENABLE_LEGAL_PACKS', product: 'ENABLE_PRODUCT_LOOKUP',
  marketplace: 'ENABLE_MARKETPLACE', nutrition: 'ENABLE_NUTRITION_SCORE', scale: 'ENABLE_SCALE',
} as const

// Flags request a provider. Only an explicitly installed implementation can run.
export function integration<K extends keyof Providers>(key: K, env = process.env, providers: Partial<Providers> = {}) {
  if (env[flags[key]] !== '1') return { status: 'disabled' as const }
  const run = providers[key]
  return run ? { status: 'available' as const, run } : { status: 'unconfigured' as const }
}

export function integrationStatus() {
  return Object.fromEntries((Object.keys(flags) as Array<keyof Providers>).map(key => [key, integration(key).status]))
}
