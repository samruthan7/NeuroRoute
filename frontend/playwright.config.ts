import { defineConfig } from '@playwright/test'
import { randomBytes } from 'node:crypto'
const origin = 'http://localhost:3100'
const sessionKey = process.env.STUDIO_PLAYWRIGHT_SESSION_KEY ??= randomBytes(32).toString('hex')
const live = process.env.STUDIO_LIVE_TESTS === '1' || process.env.STUDIO_FIXTURE_LIVE_AUTH === '1'
const studioServer = {
  command:'node node_modules/next/dist/bin/next start --hostname localhost --port 3100',url:origin,
  env:{STUDIO_MODE:'production',STUDIO_ORIGIN:origin,STUDIO_SESSION_KEY:sessionKey,
    ...(!live && {NEUROROUTE_API_ORIGIN:'http://127.0.0.1:3101'})},timeout:45000,
}
export default defineConfig({
  testDir:'./e2e',workers:1,timeout:120000,
  outputDir:'../.runtime/studio-playwright',
  use:{baseURL:origin, trace:'off', screenshot:'off', video:'off'},
  webServer:live ? studioServer : [
    {command:'node e2e/fixture-session-upstream.cjs',url:'http://127.0.0.1:3101/healthz'},
    studioServer,
  ],
})
