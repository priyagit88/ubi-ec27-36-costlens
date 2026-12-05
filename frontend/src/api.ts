// All calls to the CostLens API go through this file, so the base URL and error handling live in one place.

// Set at build time from VITE_API_BASE_URL (.env / Docker build arg); falls back to the local API.
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export type Health = {
  status: string
  database: 'up' | 'down'
}

// GET /health. Gives up after 5 s so a hanging backend shows as "unreachable" instead of loading forever.
export async function fetchHealth(): Promise<Health> {
  const response = await fetch(`${API_BASE_URL}/health`, { signal: AbortSignal.timeout(5000) })
  if (!response.ok) {
    throw new Error(`API answered ${response.status}`)
  }
  return (await response.json()) as Health
}
