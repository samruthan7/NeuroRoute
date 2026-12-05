import { redirect } from 'next/navigation'
import { backend, sessionToken } from '@/lib/server'
import { Shell } from '@/components/shell'
export default async function StudioLayout({children}: {children: React.ReactNode}) {
  const token = await sessionToken()
  if (!token) redirect('/login')
  const response = await backend('/api/v1/session', token, {signal: AbortSignal.timeout(5000)}).catch(() => null)
  if (response?.status === 401) redirect('/login')
  const workspace = response?.ok ? (await response.json()).workspace_id : null
  return <Shell workspace={workspace}>{children}</Shell>
}
