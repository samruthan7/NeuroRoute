import Link from 'next/link'
export function Brand() {
  return <Link className="brand" href="/" aria-label="NeuroRoute home"><svg width="33" height="33" viewBox="0 0 36 36" fill="none" aria-hidden="true"><rect width="36" height="36" rx="9" fill="#16304a"/><path d="M9 24V12l17 12V12M9 12h8m1 12h8" stroke="#8adcff" strokeWidth="2"/><circle cx="9" cy="12" r="2.6" fill="#c5eeff"/><circle cx="26" cy="24" r="2.6" fill="#c5eeff"/></svg><span>NeuroRoute</span></Link>
}
