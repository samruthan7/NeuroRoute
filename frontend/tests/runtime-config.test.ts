import { afterEach, expect, test, vi } from 'vitest'
import { validateRuntime } from '@/lib/runtime-config'

afterEach(() => vi.unstubAllEnvs())

test('production requires a valid key and protects public origins', () => {
  vi.stubEnv('STUDIO_MODE', 'production')
  vi.stubEnv('STUDIO_SESSION_KEY', '')
  expect(validateRuntime).toThrow('Invalid Studio production configuration')
  vi.stubEnv('STUDIO_SESSION_KEY', '0123456789abcdef'.repeat(4))
  vi.stubEnv('STUDIO_ORIGIN', 'http://studio.example')
  expect(validateRuntime).toThrow('Invalid Studio production configuration')
  vi.stubEnv('STUDIO_ORIGIN', 'https://studio.example')
  expect(validateRuntime).not.toThrow()
})

test('container permits only the named plain HTTP backend and rejects URL credentials', () => {
  vi.stubEnv('STUDIO_MODE', 'container')
  vi.stubEnv('STUDIO_SESSION_KEY', '0123456789abcdef'.repeat(4))
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'http://backend:8000')
  expect(validateRuntime).not.toThrow()
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'http://other:8000')
  expect(validateRuntime).toThrow()
  vi.stubEnv('NEUROROUTE_API_ORIGIN', 'https://name:fixture@example.test')
  expect(validateRuntime).toThrow('Invalid Studio origin configuration')
})
