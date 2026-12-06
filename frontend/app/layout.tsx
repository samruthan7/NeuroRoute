import type { Metadata } from 'next'
import './studio.css'
import './interface.css'
export const metadata: Metadata = { title: 'NeuroRoute · Computational Intelligence Studio', description: 'Inspect adaptive inference from task to verified outcome.' }
export default function Layout({children}: Readonly<{children: React.ReactNode}>) {
  return <html lang="en" suppressHydrationWarning><body>{children}</body></html>
}
