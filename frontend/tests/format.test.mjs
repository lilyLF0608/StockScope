import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import ts from 'typescript'

async function loadUtility(name) {
  const source = await readFile(new URL(`../src/utils/${name}.ts`, import.meta.url), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } })
  return import(`data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`)
}
const format = await loadUtility('format')
const market = await loadUtility('market')
const intelStatus = await loadUtility('intelStatus')
const marketPrice = await loadUtility('marketPrice')
const requestGuard = await loadUtility('requestGuard')

test('market breadth renders the snapshot date, metrics and independent pending limits', async () => {
  const source = await readFile(new URL('../src/components/MarketEnvironment.tsx', import.meta.url), 'utf8')
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext, jsx: ts.JsxEmit.ReactJSX },
  })
  const script = outputText.replace('"react/jsx-runtime"', JSON.stringify(import.meta.resolve('react/jsx-runtime')))
  const { MarketEnvironment } = await import(`data:text/javascript;base64,${Buffer.from(script).toString('base64')}`)
  const data = { indexes: [], breadth: {
    status: 'available', basic_breadth: { status: 'available' }, limit_breadth: { status: 'pending_verification' },
    trade_date: '2026-12-22', requested_trade_date: '2026-12-24', fallback_used: true,
    up_count: 1081, down_count: 4404, flat_count: 90, up_ratio: 0.193901, up_down_ratio: 0.24545867,
    limit_up_count: 0, limit_down_count: 0,
  } }
  const html = renderToStaticMarkup(createElement(MarketEnvironment, { data }))
  for (const text of ['2026-12-22', '2026-12-24', '1,081', '4,404', '90', '19.39%', '0.24546']) {
    assert.ok(html.includes(text), text)
  }
  assert.equal([...html.matchAll(/<dd>待核验<\/dd>/g)].length, 2)
  assert.ok(!html.includes('<dd>0</dd>'))
})

test('market price labels distinguish a live quote from a completed close and history', () => {
  assert.deepEqual(marketPrice.priceStatusLabel, {
    live: '实时报价', recent_close: '最近收盘', historical: '历史行情', unavailable: '行情暂不可用',
  })
  assert.equal(marketPrice.priceSourceLabel('sina_daily'), '新浪历史行情')
  assert.equal(marketPrice.priceSourceLabel('sina_index_daily'), '新浪历史行情')
  assert.equal(marketPrice.priceSourceLabel('tencent_quote'), '腾讯财经')
})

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
test('an older quote response cannot overwrite a newer response that finished first', async () => {
  let latestRequestId = 0
  let displayedPrice
  const olderRequestId = ++latestRequestId
  const newerRequestId = ++latestRequestId
  const commit = (requestId, quote) => {
    if (requestGuard.isLatestRequest(requestId, latestRequestId, false)) displayedPrice = quote.latest_price
  }
  const olderResponse = new Promise(resolve => setTimeout(() => resolve({ latest_price: 1508.07 }), 10))
  const newerResponse = Promise.resolve({ latest_price: 1508.00 })
  commit(newerRequestId, await newerResponse)
  commit(olderRequestId, await olderResponse)
  assert.equal(displayedPrice, 1508.00)
  assert.equal(requestGuard.isLatestRequest(2, 2, true), false)
})
test('quote output formats two decimals while retaining the raw API value', () => {
  const latestPrice = 1508.07
  assert.equal(format.price(latestPrice), '1,508.07')
  assert.equal(String(latestPrice), '1508.07')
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
