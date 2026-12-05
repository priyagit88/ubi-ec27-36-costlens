// All calls to the CostLens API go through this file, so the base URL, the login token and error
// handling live in one place.

// Set at build time from VITE_API_BASE_URL (.env / Docker build arg); falls back to the local API.
export const API_BASE_URL: string = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

// --- login token ------------------------------------------------------------------------------------
// Kept in sessionStorage: survives a page refresh, cleared when the tab is closed (decisions.md D-037).
const TOKEN_KEY = 'costlens.token'

export const tokenStore = {
  get: (): string | null => sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

// --- types (match the backend's response models) ----------------------------------------------------
export type Role = 'admin' | 'finops' | 'team_lead' | 'viewer'

export type User = {
  id: number
  email: string
  full_name: string
  role: Role
  team_id: string | null
  team_name: string | null
}

export type Health = {
  status: string
  database: 'up' | 'down'
}

type LoginResponse = {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: User
}

// An error the API answered with (status code + its `detail` message).
export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

// fetch() + base URL + token + 5 s timeout + readable errors.
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  const token = tokenStore.get()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (init.body) headers.set('Content-Type', 'application/json')

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
    signal: AbortSignal.timeout(5000), // a hanging backend shows as an error instead of loading forever
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(response.status, body?.detail ?? `API answered ${response.status}`)
  }
  return (await response.json()) as T
}

// --- endpoints ----------------------------------------------------------------------------------------
export const fetchHealth = () => request<Health>('/health')

export const fetchMe = () => request<User>('/auth/me')

export const login = (email: string, password: string) =>
  request<LoginResponse>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) })
