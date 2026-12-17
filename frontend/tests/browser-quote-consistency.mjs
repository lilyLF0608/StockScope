import assert from 'node:assert/strict'
import { writeFile } from 'node:fs/promises'
import { setTimeout as delay } from 'node:timers/promises'

const [cdp, frontend = 'http://127.0.0.1:5194/', outputPath] = process.argv.slice(2)
if (!cdp) throw new Error('Pass a Chrome DevTools Protocol base URL, such as http://127.0.0.1:9222')

const target = await (await fetch(`${cdp}/json/new?about:blank`, { method: 'PUT' })).json()
const socket = new WebSocket(target.webSocketDebuggerUrl)
await new Promise((resolve, reject) => {
  socket.addEventListener('open', resolve, { once: true })
  socket.addEventListener('error', reject, { once: true })
})

const pending = new Map()
const quoteResponses = []
let sequence = 0
socket.addEventListener('message', event => {
  const message = JSON.parse(event.data)
  if (pending.has(message.id)) {
    const handlers = pending.get(message.id)
    pending.delete(message.id)
    if (message.error) handlers.reject(new Error(message.error.message))
    else handlers.resolve(message.result)
    return
  }
  if (message.method !== 'Network.responseReceived') return
  const response = message.params.response
  if (response.url.includes('/api/v1/market/600519/quote') && response.status === 200) {
    quoteResponses.push({ requestId: message.params.requestId, url: response.url, status: response.status })
  }
})

function call(method, params = {}) {
  const id = ++sequence
  const result = new Promise((resolve, reject) => pending.set(id, { resolve, reject }))
  socket.send(JSON.stringify({ id, method, params }))
  return result
}

async function evaluate(expression) {
  const result = await call('Runtime.evaluate', { expression, returnByValue: true })
  assert.equal(result.exceptionDetails, undefined)
  return result.result.value
}

try {
  await call('Page.enable')
  await call('Runtime.enable')
  await call('Network.enable')
  await call('Page.navigate', { url: frontend })

  const deadline = Date.now() + 20_000
  while (!quoteResponses.length && Date.now() < deadline) await delay(100)
  assert.ok(quoteResponses.length, 'the app quote request should return HTTP 200')
  await delay(250)
  const response = await call('Network.getResponseBody', { requestId: quoteResponses[0].requestId })
  const quote = JSON.parse(response.body)

  let displayed
  while (Date.now() < deadline) {
    displayed = JSON.parse(await evaluate(`JSON.stringify((() => {
      const hero = document.querySelector('.quote-hero')
      return hero ? {
        origin: location.origin,
        ready: document.readyState,
        symbol: hero.dataset.symbol,
        latestPrice: hero.dataset.latestPrice,
        asOf: hero.dataset.asOf,
        fetchedAt: hero.dataset.fetchedAt,
        formattedPrice: hero.querySelector('.hero-price')?.textContent,
      } : null
    })())`))
    if (displayed?.asOf === quote.as_of && displayed?.fetchedAt === quote.fetched_at) break
    await delay(100)
  }

  assert.equal(quote.symbol, '600519')
  if (quote.session === 'trading') assert.equal(quote.price_status, 'live')
  else assert.ok(['recent_close', 'historical', 'unavailable'].includes(quote.price_status))
  assert.equal(displayed?.origin, new URL(frontend).origin)
  assert.equal(displayed?.ready, 'complete')
  assert.equal(displayed?.symbol, quote.symbol)
  assert.equal(displayed?.latestPrice, String(quote.latest_price))
  assert.equal(displayed?.asOf, quote.as_of)
  assert.equal(displayed?.fetchedAt, quote.fetched_at)
  assert.equal(Number(displayed?.formattedPrice?.replaceAll(',', '')), Number(quote.latest_price.toFixed(2)))

  const evidence = { result: 'PASS', request: quoteResponses[0], quote, displayed }
  if (outputPath) await writeFile(outputPath, JSON.stringify(evidence, null, 2), 'utf8')
  console.log(JSON.stringify(evidence, null, 2))
} finally {
  socket.close()
  await fetch(`${cdp}/json/close/${target.id}`)
}
