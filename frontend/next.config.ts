import type { NextConfig } from 'next'
import path from 'node:path'
const config: NextConfig = {
  turbopack: {root: path.resolve(process.cwd(), '..')},
  outputFileTracingRoot: path.resolve(process.cwd(), '..'),
  output: process.env.STUDIO_STANDALONE === '1' ? 'standalone' : undefined,
  poweredByHeader: false,
  async headers() {
    return [{ source: '/:path*', headers: [
      { key: 'X-Frame-Options', value: 'DENY' },
      { key: 'Referrer-Policy', value: 'no-referrer' },
      { key: 'X-Content-Type-Options', value: 'nosniff' },
      { key: 'Content-Security-Policy', value: "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'" },
      { key: 'Permissions-Policy', value: 'camera=(), microphone=(), geolocation=()' },
    ] }]
  },
}
export default config
