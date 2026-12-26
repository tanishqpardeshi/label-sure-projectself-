import fs from 'node:fs'
import path from 'node:path'
import { serialize, deserialize } from 'node:v8'

// Local single-process pilot storage. Separate from the Python/Alembic database.
// Atomic replacement keeps the previous checkpoint intact if writing fails.
export function openCheckpoint(directory: string) {
  fs.mkdirSync(directory, { recursive: true, mode: 0o700 })
  fs.chmodSync(directory, 0o700)
  const file = path.join(directory, 'state.bin')
  const lock = path.join(directory, 'server.lock')
  if (fs.existsSync(lock)) {
    const pid = Number(fs.readFileSync(lock, 'utf8'))
    if (!Number.isSafeInteger(pid) || pid < 1) throw new Error('Invalid storage lock; operator review required.')
    try { process.kill(pid, 0); throw new Error('Storage is already open by a running process.') }
    catch (error) {
      if ((error as NodeJS.ErrnoException).code !== 'ESRCH') throw error
      fs.unlinkSync(lock)
    }
  }
  const fd = fs.openSync(lock, 'wx', 0o600)
  fs.writeFileSync(fd, String(process.pid)); fs.closeSync(fd)
  const release = () => { if (fs.existsSync(lock) && fs.readFileSync(lock, 'utf8') === String(process.pid)) fs.unlinkSync(lock) }
  process.once('exit', release)
  return {
    read(): unknown { return fs.existsSync(file) ? deserialize(fs.readFileSync(file)) : null },
    write(state: unknown, _retry?: boolean) {
      const temporary = path.join(directory, `state.${process.pid}.tmp`)
      const output = fs.openSync(temporary, 'w', 0o600)
      try { fs.writeFileSync(output, serialize(state)); fs.fsyncSync(output) }
      finally { fs.closeSync(output) }
      fs.renameSync(temporary, file)
      const dir = fs.openSync(directory, 'r')
      try { fs.fsyncSync(dir) } finally { fs.closeSync(dir) }
    },
    close() { release(); process.removeListener('exit', release) },
  }
}
