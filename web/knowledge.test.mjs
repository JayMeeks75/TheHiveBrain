import assert from 'node:assert/strict'
import { test } from 'node:test'
import { build } from 'esbuild'

const compiled = await build({
  entryPoints: ['src/knowledgeFormat.ts'], bundle: true, platform: 'node', format: 'cjs', write: false,
})
const loaded = { exports: {} }
new Function('module', 'exports', compiled.outputFiles[0].text)(loaded, loaded.exports)
const { bytes, percent, age, sparkline, jobActions, band } = loaded.exports

test('byte, percent and age labels are stable', () => {
  assert.equal(bytes(512), '512 B')
  assert.equal(bytes(25 * 1024 * 1024), '25 MB')
  assert.equal(bytes(1536), '1.5 KB')
  assert.equal(bytes(null), '—')
  assert.equal(percent(0.4567), '46%')
  assert.equal(age(0.01), 'under 1 h')
  assert.equal(age(0.5), '12 h')
  assert.equal(age(31.6), '32 d')
})

test('sparkline scales and clamps coverage history', () => {
  assert.equal(sparkline([0, 0.5, 2], 100, 20), '0,20 50,10 100,0')
  assert.equal(sparkline([]), '')
})

test('job controls follow the backend state machine', () => {
  assert.deepEqual(jobActions.proposed, ['approve', 'reject'])
  assert.deepEqual(jobActions.paused, ['resume', 'cancel'])
  assert.equal(jobActions.complete, undefined)
  assert.deepEqual([0, 0.3, 0.7, 1].map(band), ['none', 'thin', 'partial', 'complete'])
})
