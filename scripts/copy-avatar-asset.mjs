import { copyFileSync, mkdirSync, statSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const source = resolve(root, 'frontend/public/models/jalrakshak_avatar.glb')
const target = resolve(root, 'public/models/jalrakshak_avatar.glb')

try {
  statSync(source)
} catch {
  throw new Error(`Existing JalRakshak avatar was not found at ${source}`)
}

mkdirSync(dirname(target), { recursive: true })
copyFileSync(source, target)
console.log('Prepared the existing JalRakshak avatar for Vite without moving or modifying its source.')
