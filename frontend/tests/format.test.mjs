import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import ts from 'typescript'

async function loadUtility(name) {
  const source = await readFile(new URL(`../src/utils/${name}.ts`, import.meta.url), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } })
  return import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`)
}
const format = await loadUtility('format')
const market = await loadUtility('market')

test('civil dates do not shift and intraday timestamps display Beijing time', () => {
  assert.equal(format.displayTime('2026-11-27'), '2026-11-27')
  assert.match(format.displayTime('2026-11-27T01:35:00Z'), /09:35/)
  assert.equal(format.displayTime('2026-11-27T01:35:00Z'), format.displayTime('2026-11-27T09:35:00+08:00'))
})
test('Chinese volume formatting preserves shares, rather than converting to lots', () => {
  assert.equal(format.compact(20000, '股'), '2.00万股')
  assert.equal(format.compact(300000000, '元'), '3.00亿元')
})
test('missing and nonfinite metrics never render undefined or NaN', () => {
  for (const value of [undefined, null, NaN, Infinity]) {
    assert.equal(format.price(value), '—')
    assert.equal(format.compact(value), '—')
  }
})
test('color modes reverse semantic colors and keep zero neutral', () => {
  const cn = market.marketColors('red-up'), international = market.marketColors('green-up')
  assert.equal(cn.up, international.down)
  assert.equal(cn.down, international.up)
  assert.equal(market.directionColor(0, cn), cn.neutral)
  assert.equal(market.directionColor(-1, cn), cn.down)
  assert.equal(market.directionColor(1, international), international.up)
})
