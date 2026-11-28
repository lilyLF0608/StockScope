// Executes the exact API module transformed by the running Vite server.
// This verifies HTTP integration, not browser rendering or DOM interaction.
import assert from 'node:assert/strict'

const moduleResponse = await fetch('http://127.0.0.1:5173/src/services/api.ts')
assert.equal(moduleResponse.status, 200)
const source = await moduleResponse.text()
const api = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`)
const items = await api.searchStocks('贵州茅台')
assert.equal(items[0].symbol, '600519')
const first = await api.getQuote(items[0].symbol)
const nextItems = await api.searchStocks('000001')
const next = await api.getQuote(nextItems.find(item => item.symbol === '000001').symbol)
assert.equal(first.name, '贵州茅台')
assert.equal(next.name, '平安银行')
assert.notEqual(first.symbol, next.symbol)
assert.notEqual(first.price, next.price)
const history = await api.getHistory(next.symbol, '1M')
assert.equal(history.points.length, 20)
assert.equal(history.points.at(-1).close, next.price)
const unknown = await api.getQuote('600000')
assert.match(unknown.name, /模拟标的/)
assert.equal(unknown.is_mock, true)
await assert.rejects(api.getQuote('INVALID'), /有效/)
assert.deepEqual(await api.searchStocks('不存在的股票'), [])
console.log(JSON.stringify({
  result: 'PASS', source: 'Vite-transformed frontend API service',
  initial: { symbol: first.symbol, name: first.name, price: first.price },
  switched: { symbol: next.symbol, name: next.name, price: next.price },
  historyPoints: history.points.length, invalidSymbol: 'friendly error thrown',
  unknownLegalSymbol: unknown.symbol, browserInteraction: 'not tested',
}, null, 2))
