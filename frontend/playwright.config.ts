import { defineConfig } from '@playwright/test'
import { randomBytes } from 'node:crypto'
const origin = 'http://localhost:3100'
const sessionKey = process.env.STUDIO_PLAYWRIGHT_SESSION_KEY ??= randomBytes(32).toString('hex')
export default defineConfig({
  testDir:'./e2e',workers:1,timeout:120000,
  outputDir:'../.runtime/studio-playwright',
  use:{baseURL:origin, trace:'off', screenshot:'off', video:'off'},
  webServer:{command:'node node_modules/next/dist/bin/next start --hostname localhost --port 3100',url:origin,
    env:{STUDIO_MODE:'production',STUDIO_ORIGIN:origin,STUDIO_SESSION_KEY:sessionKey},timeout:45000},
})
