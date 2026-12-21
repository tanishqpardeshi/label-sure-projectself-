import type { RequestHandler } from 'express'

export function demoAccounts(env: NodeJS.ProcessEnv) {
  const value = env.ENABLE_DEMO_ACCOUNTS ?? env.LABELSURE_DEMO
  return value === '1' || value === 'true'
}

export function validateEnvironment(env: NodeJS.ProcessEnv) {
  const production = env.NODE_ENV === 'production'
  const remote = env.LABELSURE_STORAGE === 'postgres-s3'
  if (!remote && (production || (env.LABELSURE_STORAGE && env.LABELSURE_STORAGE !== 'local')))
    throw Error('Set LABELSURE_STORAGE=postgres-s3 for production')
  if (remote) {
    for (const name of ['DATABASE_URL','S3_ENDPOINT','S3_BUCKET','S3_ACCESS_KEY','S3_SECRET_KEY'])
      if (!env[name]?.trim()) throw Error('Missing ' + name)
    const endpoint = new URL(env.S3_ENDPOINT!)
    const db = new URL(env.DATABASE_URL!)
    if (!['postgres:', 'postgresql:'].includes(db.protocol) || !db.hostname ||
        !['http:', 'https:'].includes(endpoint.protocol) || endpoint.origin + '/' !== endpoint.href ||
        (production && (endpoint.protocol !== 'https:' || db.searchParams.get('sslmode') !== 'verify-full')))
      throw Error('Invalid storage URL or missing verified TLS')
  }
  if (!production) return
  if (!['0','false'].includes(env.ENABLE_DEMO_ACCOUNTS ?? env.LABELSURE_DEMO ?? '') || env.COOKIE_SECURE !== 'true' ||
      !env.APP_ORIGIN?.startsWith('https://') || new URL(env.APP_ORIGIN).origin !== env.APP_ORIGIN ||
      (env.SESSION_SECRET?.trim().length ?? 0) < 32 ||
      !/^[1-9]\d*$/.test(env.SESSION_TTL_SECONDS || '') || Number(env.SESSION_TTL_SECONDS) > 86400)
    throw Error('Check ENABLE_DEMO_ACCOUNTS, COOKIE_SECURE, APP_ORIGIN, SESSION_SECRET and SESSION_TTL_SECONDS')
}

// Same-origin browser deployment. No cross-origin credentials or wildcard CORS.
export function apiGuard(origin: string): RequestHandler {
  const counts = new Map<string, number>()
  let until = 0
  return (req, res, next) => {
    if (req.headers.origin !== undefined && req.headers.origin !== origin)
      return res.status(403).json({ detail: 'Origin denied.' })
    if (Date.now() >= until) { counts.clear(); until = Date.now() + 60000 }
    const key = req.ip || 'unknown'
    const count = (counts.get(key) ?? 0) + 1
    if (count > 180) return res.status(429).json({ detail: 'Request limit reached. Retry in one minute.' })
    counts.set(key, count)
    next()
  }
}
