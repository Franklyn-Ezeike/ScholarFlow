import type { components } from './schema'
import { useAuth } from '@/stores/auth'

export type S = components['schemas']

export class ApiError extends Error {
  status: number
  code: string
  details: unknown
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

const BASE = import.meta.env.VITE_API_URL ?? ''

async function toError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json()
    const e = body?.error
    if (e) {
      let msg: string = e.message
      if (e.code === 'validation_error' && Array.isArray(e.details)) {
        msg = e.details.map((d: { field: string; message: string }) => `${d.field}: ${d.message}`).join('; ')
      }
      return new ApiError(res.status, e.code, msg, e.details)
    }
    return new ApiError(res.status, 'http_error', typeof body?.detail === 'string' ? body.detail : res.statusText)
  } catch {
    return new ApiError(res.status, 'http_error', res.status >= 500 ? 'The server had a problem. Please retry.' : res.statusText)
  }
}

function headers(extra?: HeadersInit): Headers {
  const h = new Headers(extra)
  const token = useAuth.getState().token
  if (token) h.set('Authorization', `Bearer ${token}`)
  return h
}

export async function api<T>(
  path: string,
  opts: { method?: string; body?: unknown; form?: FormData; signal?: AbortSignal } = {},
): Promise<T> {
  const h = headers()
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) {
    h.set('Content-Type', 'application/json')
    body = JSON.stringify(opts.body)
  }
  let res: Response
  try {
    res = await fetch(`${BASE}/api${path}`, { method: opts.method ?? (body ? 'POST' : 'GET'), headers: h, body, signal: opts.signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'network_error', 'Cannot reach the server. Check your connection and that the API is running.')
  }
  if (res.status === 401 && useAuth.getState().token) {
    useAuth.getState().clear()
  }
  if (!res.ok) throw await toError(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export async function apiStream(path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
  const h = headers({ 'Content-Type': 'application/json', Accept: 'text/event-stream' })
  let res: Response
  try {
    res = await fetch(`${BASE}/api${path}`, { method: 'POST', headers: h, body: JSON.stringify(body), signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new ApiError(0, 'network_error', 'Cannot reach the server.')
  }
  if (!res.ok) throw await toError(res)
  return res
}
