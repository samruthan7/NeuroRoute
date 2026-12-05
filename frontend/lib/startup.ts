import { validateRuntime } from './runtime-config'

export function validateStartup() {
  try {
    validateRuntime()
  } catch {
    console.error('Invalid Studio runtime configuration. Check the deployment guide.')
    process.exit(1)
  }
}
