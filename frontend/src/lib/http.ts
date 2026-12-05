import { env } from '@/lib/env'
import { supabase } from '@/lib/supabase'

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
export type ApiPath = `/${string}`

interface ApiErrorOptions extends ErrorOptions {
  status?: number
  detail?: unknown
  isNetworkError?: boolean
}

export class ApiError extends Error {
  readonly status: number | null
  readonly detail: unknown
  readonly isNetworkError: boolean

  constructor(message: string, options?: ApiErrorOptions) {
    super(message, options)
    this.name = 'ApiError'
    this.status = options?.status ?? null
    this.detail = options?.detail
    this.isNetworkError = options?.isNetworkError ?? false
  }
}

export async function request<T>(method: Method, path: ApiPath, body?: unknown): Promise<T> {
  const { data: { session }, error } = await supabase.auth.getSession()
  if (error) {
    throw new ApiError('Could not read the Supabase session', { cause: error })
  }

  const headers = new Headers({ Accept: 'application/json' })
  if (session) headers.set('Authorization', `Bearer ${session.access_token}`)
  const json = JSON.stringify(body)
  if (json !== undefined) headers.set('Content-Type', 'application/json')

  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 30_000)
  let response: Response
  let text: string
  try {
    response = await fetch(`${env.apiBaseUrl}${path}`, {
      method,
      headers,
      body: json,
      signal: controller.signal,
    })
    text = await response.text()
  } catch (cause) {
    if (controller.signal.aborted) {
      throw new ApiError('The API request timed out', { cause })
    }
    throw new ApiError('Could not reach the API', { cause, isNetworkError: true })
  } finally {
    clearTimeout(timeout)
  }

  let payload: unknown
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch (cause) {
      if (response.ok) {
        throw new ApiError('The API returned invalid JSON', { status: response.status, cause })
      }
      payload = text
    }
  }

  if (!response.ok) {
    const detail = typeof payload === 'object' && payload !== null && 'detail' in payload
      ? payload.detail
      : payload
    const message = typeof detail === 'string' ? detail : `API request failed (${response.status})`
    throw new ApiError(message, { status: response.status, detail })
  }

  return payload as T
}
