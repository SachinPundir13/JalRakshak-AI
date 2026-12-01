import { execFileSync } from 'node:child_process'
import process from 'node:process'
import { createInterface } from 'node:readline'
import { build, preview } from 'vite'

execFileSync(process.execPath, ['scripts/copy-avatar-asset.mjs'], { stdio: 'inherit' })
execFileSync(process.execPath, ['node_modules/typescript/bin/tsc', '-p', 'tsconfig.json'], { stdio: 'inherit' })
await build()

const port = Number(process.env.PLAYWRIGHT_PORT ?? 4174)
const server = await preview({ preview: { host: '127.0.0.1', port, strictPort: true } })
let closing = false
const shutdown = () => new Promise((resolve, reject) => {
  if (closing) {
    resolve()
    return
  }
  closing = true
  server.httpServer.close((error) => {
    if (error && error.code !== 'ERR_SERVER_NOT_RUNNING') {
      reject(error)
      return
    }
    resolve()
  })
  server.httpServer.closeIdleConnections?.()
  server.httpServer.closeAllConnections?.()
})

await new Promise((resolve) => {
  const onSignal = () => {
    process.stdin.pause()
    process.stdin.destroy()
    void shutdown().then(resolve, (error) => {
      console.error('Unable to close Vite preview server cleanly:', error)
      process.exitCode = 1
      resolve()
    })
  }
  process.once('SIGINT', onSignal)
  process.once('SIGTERM', onSignal)
  process.once('SIGBREAK', onSignal)
  const commands = createInterface({ input: process.stdin })
  commands.on('line', (line) => {
    if (line.trim() === 'shutdown') {
      commands.close()
      onSignal()
    }
  })
})
