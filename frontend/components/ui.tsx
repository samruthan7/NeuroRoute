import Link from 'next/link'
import { ApiError } from '@/lib/client'
export function Failure({error}: {error: unknown}) {
  return <div className="error" role="alert">{error instanceof Error ? error.message : 'Unable to load this view.'} {error instanceof ApiError && error.status === 401 && <Link href="/login">Sign in</Link>}</div>
}
export function Loading() { return <div role="status" className="skeleton"><span>Loading workspace data…</span><i aria-hidden="true"/><i aria-hidden="true"/><i aria-hidden="true"/></div> }
export function Details({value, title = 'Backend record'}: {value: unknown; title?: string}) {
  return <details><summary>{title}</summary><pre>{JSON.stringify(value, null, 2)}</pre></details>
}
export function Empty({children}: {children:React.ReactNode}) { return <div className="panel empty">{children}</div> }
export function Label({value}: {value:string}) { return <span className={'badge state-' + value}>{value.replaceAll('_',' ')}</span> }
