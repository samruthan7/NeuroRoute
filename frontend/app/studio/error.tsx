'use client'
export default function ErrorBoundary({reset}: {reset: () => void}) {
  return <section className="panel" role="alert"><h2>Studio view unavailable</h2><p>Try loading this view again.</p><button onClick={reset}>Retry</button></section>
}
