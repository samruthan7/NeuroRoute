// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { ApiError, api, percent, seconds } from '@/lib/client'
import { budget, snapshot } from '@/lib/contracts'
import { Empty, Failure, Label } from '@/components/ui'
import { studioUrl } from '@/lib/navigation'
afterEach(()=>{cleanup();vi.unstubAllGlobals()})
it('validates strictly typed snapshot payloads',async()=>{
  vi.stubGlobal('fetch',vi.fn().mockResolvedValue(Response.json({ status:'completed' })))
  await expect(api('graphs/example',snapshot)).rejects.toThrow('invalid response')
})
it('preserves missing metrics and formats full precision inputs',()=>{
  expect(percent(null)).toBe('Unavailable')
  expect(percent(19/30)).toBe('63.3%')
  expect(seconds(11179.51)).toBe('11.18 s')
})
it('enforces graph budget boundaries',()=>{
  expect(budget.safeParse({deadline_seconds:.1,max_output_tokens:512,max_attempts:12}).success).toBe(true)
  expect(budget.safeParse({deadline_seconds:121,max_output_tokens:0,max_attempts:13}).success).toBe(false)
})
it('renders a sign-in recovery link for expired sessions',()=>{
  render(<Failure error={new ApiError(401)}/>)
  expect(screen.getByRole('alert').textContent).toContain('session')
  expect(screen.getByRole('link',{name:'Sign in'}).getAttribute('href')).toBe('/login')
})
it('renders empty states and explicit verification labels',()=>{
  render(<><Empty>No matching journal events recorded.</Empty><Label value="unsupported"/></>)
  expect(screen.getByText('No matching journal events recorded.')).toBeTruthy()
  expect(screen.getByText('unsupported')).toBeTruthy()
})
it('keeps execution selection in the view URL',()=>{
  expect(studioUrl('verification','abc')).toBe('/studio/verification?execution=abc')
})
