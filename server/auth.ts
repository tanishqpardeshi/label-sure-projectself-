import { randomBytes, scrypt, timingSafeEqual } from 'node:crypto'
import { promisify } from 'node:util'
const derive = promisify(scrypt)
export async function hashPassword(password: string): Promise<string> {
  if (password.length < 12 || password.length > 256) throw new Error('Use a password of 12–256 characters.')
  const salt = randomBytes(16).toString('hex')
  const key = await derive(password, salt, 64) as Buffer
  return `scrypt:${salt}:${key.toString('hex')}`
}
export async function verifyPassword(password: string, stored?: string): Promise<boolean> {
  if (password.length > 256) return false
  if (!stored) {
    // Keep the password-work factor the same for unknown and disabled accounts.
    await derive(password, randomBytes(16).toString('hex'), 64)
    return false
  }
  const [scheme, salt, encoded] = stored.split(':')
  if (scheme !== 'scrypt' || !salt || !encoded) return false
  const expected = Buffer.from(encoded, 'hex')
  const actual = await derive(password, salt, 64) as Buffer
  return expected.length === actual.length && timingSafeEqual(expected, actual)
}
