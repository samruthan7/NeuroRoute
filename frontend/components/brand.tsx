import Link from 'next/link'
export function Brand() {
  return <Link className="brand" href="/" aria-label="NeuroRoute home"><svg width="32" height="32" viewBox="0 0 36 36" fill="none" aria-hidden="true"><rect width="36" height="36" rx="9" fill="#1a2422"/><path d="M8 18h7m0 0 6-7h7m-13 7 6 7h7" stroke="#b7f39c" strokeWidth="2" strokeLinecap="round"/><circle cx="8" cy="18" r="2.5" fill="#f8f6ee"/><circle cx="28" cy="11" r="2.5" fill="#b7f39c"/><circle cx="28" cy="25" r="2.5" fill="#b7f39c"/></svg><span>NeuroRoute</span></Link>
}
