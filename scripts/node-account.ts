// Offline operator-only provisioning/recovery. Stop the Node server first.
// Read JSON from stdin so passwords do not appear in process arguments.
import fs from 'node:fs'
import { hashPassword } from '../server/auth.ts'
import { bootstrap, closeStorage, db, initializeStorage, persist, uid, ROLES, audit } from '../server/store.ts'
import type { Role } from '../server/store.ts'
const input = JSON.parse(fs.readFileSync(0, 'utf8'))
if (!ROLES.includes(input.role as Role) || typeof input.email !== 'string' || !input.email.includes('@') || typeof input.password !== 'string') {
  throw new Error('Provide email, role and password through JSON on stdin.')
}
const passwordHash = await hashPassword(input.password)
await initializeStorage()
bootstrap()
const email = input.email.trim().toLowerCase()
const existing = Array.from(db.users.values()).find(user => user.email === email)
const id = existing?.id || uid()
db.users.set(id, {
  id, email, name: String(input.name || email).slice(0, 70), role: input.role, active: true,
  password_hash: passwordHash, prefs: existing?.prefs || { assignment: true, batch: true, review: true, rules: true },
})
for (const [key, session] of db.sessions) if (session.user_id === id) db.sessions.delete(key)
audit(null, existing ? 'account.operator_recovery' : 'account.operator_provision', id)
await persist()
await closeStorage()
console.log('Account saved; existing sessions invalidated.')
