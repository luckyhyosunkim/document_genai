import { request, type ApiPath } from '@/lib/http'

export { ApiError } from '@/lib/http'

export const api = {
  get: <T = unknown>(path: ApiPath) => request<T>('GET', path),
  post: <T = unknown>(path: ApiPath, body?: unknown) => request<T>('POST', path, body),
  put: <T = unknown>(path: ApiPath, body?: unknown) => request<T>('PUT', path, body),
  patch: <T = unknown>(path: ApiPath, body?: unknown) => request<T>('PATCH', path, body),
  delete: <T = unknown>(path: ApiPath) => request<T>('DELETE', path),
}
