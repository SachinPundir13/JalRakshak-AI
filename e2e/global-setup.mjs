import { spawn } from 'node:child_process'
import process from 'node:process'
import { setTimeout as delay } from 'node:timers/promises'

const port = Number(process.env.PLAYWRIGHT_PORT ?? 4174)
const url = `http://127.0.0.1:${port}`

export default async function globalSetup() {
  const server = spawn(process.execPath, ['e2e/preview-server.mjs'], {
    cwd: process.cwd(),
    env: { ...process.env, PLAYWRIGHT_PORT: String(port) },
    stdio: ['pipe', 'inherit', 'inherit'],
  })
  let exit
  const exited = new Promise((resolve) => {
    server.once('exit', (code, signal) => {
      exit = { code, signal }
      resolve(exit)
    })
  })

  const shutdown = async () => {
    if (server.exitCode !== null || server.signalCode !== null) return
    server.stdin.write('shutdown\n')
    const result = await exited
    if (result.code !== 0) {
      throw new Error(`Vite preview process exited with code ${result.code ?? result.signal}`)
    }
  }

  try {
    const deadline = Date.now() + 120_000
    while (Date.now() < deadline) {
      if (server.exitCode !== null || server.signalCode !== null) {
        throw new Error(`Vite preview exited before becoming ready (${server.exitCode ?? server.signalCode})`)
      }
      try {
        const response = await fetch(url, { signal: AbortSignal.timeout(1000) })
        if (response.ok) {
          return shutdown
        }
      } catch {
        // The build and preview server may still be starting.
      }
      await delay(250)
    }
    throw new Error(`Vite preview did not become ready at ${url} within 120 seconds`)
  } catch (error) {
    await shutdown().catch((shutdownError) => {
      console.error('Preview cleanup after setup failure also failed:', shutdownError)
    })
    throw error
  }
}
