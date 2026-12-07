// Frontend logging (decisions.md D-051): one small helper so every log line looks the same in the
// browser console (DevTools → Console):  [CostLens] api.error { method, path, status, requestId, … }
//
// - api.error / api.unreachable: every failed API call. The requestId is the one the backend logged
//   for the same request, so a browser error can be matched to the server log line.
// - auth.*: logins, logouts and expired sessions (user id and role only; never emails, passwords
//   or tokens).
// - app.crash: errors nothing else caught (window "error" / "unhandledrejection").
// Lines stay in the browser; nothing is sent to a server (owner's choice in D-051).

export type LogLevel = 'info' | 'warn' | 'error'
export type LogFields = Record<string, string | number | boolean | null | undefined>

function write(level: LogLevel, event: string, fields: LogFields = {}) {
  console[level](`[CostLens] ${event}`, { time: new Date().toISOString(), ...fields })
}

export const log = {
  info: (event: string, fields?: LogFields) => write('info', event, fields),
  warn: (event: string, fields?: LogFields) => write('warn', event, fields),
  error: (event: string, fields?: LogFields) => write('error', event, fields),
}

// Log errors that escaped every component and promise handler (registered once, in main.tsx).
export function logUncaughtErrors(target: Window = window) {
  target.addEventListener('error', (event) => {
    log.error('app.crash', { message: event.message, source: event.filename, line: event.lineno })
  })
  target.addEventListener('unhandledrejection', (event) => {
    const reason = event.reason
    log.error('app.crash', { message: reason instanceof Error ? reason.message : String(reason) })
  })
}
