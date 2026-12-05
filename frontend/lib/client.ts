import { z } from 'zod'
export class ApiError extends Error {
  constructor(public status: number, detail?: unknown) {
    super(status === 401 ? 'Your session expired or is missing. Sign in again.'
      : status === 403 ? 'This operation is unavailable for your workspace.'
      : status === 404 ? 'This record is missing or unavailable to your workspace.'
      : status === 503 ? 'The backend or a required dependency is unavailable.'
      : typeof detail === 'string' ? detail.replaceAll('_',' ')
      : Array.isArray(detail) ? detail.map((item) => item.msg).join(' · ')
      : 'The request could not be completed.')
  }
}
export async function api<T>(path: string, schema: z.ZodType<T>, init?: RequestInit): Promise<T> {
  const response = await fetch('/api/studio/' + path, { ...init, cache: 'no-store' })
  const json = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, json?.error ?? json?.detail)
  const result = schema.safeParse(json)
  if (!result.success) throw new Error('The backend returned an invalid response.')
  return result.data
}
export function post(body?: unknown, key?: string): RequestInit {
  return { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body),
    headers: key ? { 'Idempotency-Key': key } : undefined }
}
export const seconds = (ms: number | null | undefined) => ms == null ? 'Unavailable' : (ms / 1000).toFixed(2) + ' s'
export const percent = (value: number | null | undefined) => value == null ? 'Unavailable' : (value * 100).toFixed(1) + '%'
