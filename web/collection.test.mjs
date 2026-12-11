import assert from 'node:assert/strict'
import { test } from 'node:test'
import { build } from 'esbuild'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const compiled = await build({
  entryPoints: ['src/uploads.ts'], bundle: true, platform: 'node', format: 'cjs', write: false,
})
const loaded = { exports: {} }
new Function('module', 'exports', 'require', compiled.outputFiles[0].text)(loaded, loaded.exports, require)
const { dropped } = loaded.exports

const file = (path) => ({
  isFile: true, fullPath: path,
  file: (resolve) => resolve({name: path.split('/').at(-1)}),
})
const folder = (...batches) => ({
  isFile: false,
  createReader: () => ({readEntries(resolve) { resolve(batches.shift() || []) }}),
})

test('folder drops preserve all nested paths and browser batches', async () => {
  const items = [folder([folder([file('/one/nested/readme.md')])], [file('/one/second.txt')]),
    folder([file('/two/another.txt')])].map(root => ({webkitGetAsEntry: () => root}))
  const output = await dropped({items, files: []})
  assert.deepEqual(output.map(item => item.path), ['one/nested/readme.md', 'one/second.txt', 'two/another.txt'])
})

test('plain files remain available when the browser provides no directory entries', async () => {
  const input = {name: 'plain.txt'}
  assert.deepEqual(await dropped({items: [], files: [input]}), [{file: input, path: 'plain.txt'}])
})
