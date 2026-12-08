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
const intelStatus = await loadUtility('intelStatus')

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

test('fetch statuses distinguish success, partial success, failure, and skipped', () => {
  assert.equal(intelStatus.normalizeFetchStatus('success'), 'success')
  assert.equal(intelStatus.normalizeFetchStatus('partial'), 'partial_success')
  assert.equal(intelStatus.normalizeFetchStatus('partial_success'), 'partial_success')
  assert.equal(intelStatus.normalizeFetchStatus('failed'), 'failed')
  assert.equal(intelStatus.normalizeFetchStatus('skipped'), 'skipped')
  assert.equal(intelStatus.fetchStatusLabel('partial'), '部分成功')
})

test('Tavily result timestamp is marked unverified and fetch time is separate', () => {
  const shown = intelStatus.articleTimeDisplay({
    source: 'tavily_search',
    published_at: '2026-12-08 18:25',
    fetched_at: '2026-12-08T10:25:45.436081+00:00',
  })
  assert.equal(shown.label, '网页时间（未核实）')
  assert.match(shown.fetchedAt, /系统抓取于/)
  assert.equal(intelStatus.articleTimeDisplay({
    source: 'eastmoney_news',
    published_at: '2026-12-08 18:25',
    fetched_at: '2026-12-08T10:25:45.436081+00:00',
  }).label, '发布时间')
})

test('source errors get concise user guidance while detail remains available', () => {
  assert.equal(intelStatus.friendlyFetchError('HTTP 429'), '上游请求过于频繁，请稍后重试。')
  assert.equal(intelStatus.friendlyFetchError('ssl UNEXPECTED_EOF_WHILE_READING'), '安全连接中断，请稍后重试。')
  assert.equal(intelStatus.friendlyFetchError('未配置 TAVILY_API_KEY'), '未启用，已跳过本次搜索。')
})
