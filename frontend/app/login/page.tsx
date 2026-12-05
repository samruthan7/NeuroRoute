'use client'
import { useState } from 'react'
import { Brand } from '@/components/brand'
export default function Login() {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  return <main className="login"><section className="panel"><Brand/><h1>Workspace sign-in</h1><p>Use the owner-scoped token issued for your NeuroRoute workspace.</p>
    <form onSubmit={async (event) => {
      event.preventDefault()
      const form = event.currentTarget
      const token = new FormData(form).get('token')
      setError(''); setBusy(true)
      try {
        const response = await fetch('/api/session', { method: 'POST', body: JSON.stringify({token}), headers: {'Content-Type':'application/json'} })
        if (!response.ok) throw new Error((await response.json().catch(() => null))?.detail ?? 'Sign-in failed.')
        form.reset()
        location.replace('/studio')
      } catch (failure) { setError(failure instanceof Error ? failure.message : 'Sign-in failed.') }
      finally { setBusy(false) }
    }}><label>Workspace token<input name="token" type="password" required pattern="[A-Za-z0-9_-]{43}" autoComplete="current-password"/></label>
    {error && <p role="alert" className="error">{error}</p>}<button className="primary" disabled={busy}>{busy ? 'Checking workspace…' : 'Sign in'}</button></form>
  </section></main>
}
