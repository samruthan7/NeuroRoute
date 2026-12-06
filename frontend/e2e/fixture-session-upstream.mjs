import { createServer } from 'node:http'

// Only the offline Playwright suite uses this loopback fixture. Browser API
// responses are mocked separately in that suite.
createServer((request, response) => {
  response.setHeader('Content-Type', 'application/json')
  if (request.url === '/healthz') return response.end('{}')
  if (
    request.method === 'GET' &&
    request.url === '/api/v1/session' &&
    request.headers.authorization === 'Bearer ' + 'a'.repeat(43)
  ) {
    return response.end(JSON.stringify({ workspace_id: 'offline-playwright' }))
  }
  response.statusCode = 401
  response.end('{}')
}).listen(3101, '127.0.0.1')
