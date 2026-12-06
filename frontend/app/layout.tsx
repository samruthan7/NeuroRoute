import type { Metadata } from 'next'
import 'katex/dist/katex.min.css'
import './studio.css'
import './interface.css'
import './assistant.css'

export const metadata: Metadata = {
  title: 'NeuroRoute · Adaptive Computational AI Assistant',
  description:
    'Multimodal AI assistant powered by adaptive computational orchestration, trained ML routing estimators, dynamic DAG execution, retrieval, and verification.',
}

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>{children}</body>
    </html>
  )
}
