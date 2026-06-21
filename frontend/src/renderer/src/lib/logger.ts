/**
 * Simple frontend logger that sends logs to the backend file.
 * Also logs to browser console for development.
 */

const API_BASE = 'http://localhost:8000/api/v1'

let enabled = true
let queue: Array<{ level: string; message: string; data?: any }> = []
let flushing = false

async function flush(): Promise<void> {
  if (flushing || queue.length === 0) return
  flushing = true
  const batch = queue.splice(0)
  try {
    await fetch(`${API_BASE}/log`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        level: batch[0].level,
        message: batch.map(e => e.message).join(' | '),
        data: batch.map(e => e.data ? JSON.stringify(e.data).slice(0, 500) : '').filter(Boolean).join(' | '),
      }),
    })
  } catch {
    // silently fail - can't log if the logging system is down
  } finally {
    flushing = false
    if (queue.length > 0) flush()
  }
}

function enqueue(level: string, message: string, data?: any): void {
  if (!enabled) return
  queue.push({ level, message, data })
  if (queue.length >= 5) flush()
  setTimeout(() => flush(), 2000)
}

export const logger = {
  info(message: string, data?: any) {
    console.log(`[info] ${message}`, data || '')
    enqueue('info', message, data)
  },

  warn(message: string, data?: any) {
    console.warn(`[warn] ${message}`, data || '')
    enqueue('warn', message, data)
  },

  error(message: string, data?: any) {
    console.error(`[error] ${message}`, data || '')
    enqueue('error', message, data)
  },

  disable() { enabled = false },
  enable() { enabled = true },
}
