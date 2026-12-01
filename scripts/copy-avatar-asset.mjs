import { copyFileSync, mkdirSync, statSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

const target = resolve(root, 'public/models/jalrakshak_avatar.glb')
const alternateSource = resolve(root, 'frontend/public/models/jalrakshak_avatar.glb')

try {
  statSync(target)
  console.log('Existing JalRakshak avatar found in public/models.')
} catch {
  try {
    statSync(alternateSource)
    mkdirSync(dirname(target), { recursive: true })
    copyFileSync(alternateSource, target)
    console.log('Copied existing JalRakshak avatar into public/models.')
  } catch {
    throw new Error('JalRakshak avatar was not found in either expected location.')
  }
}
