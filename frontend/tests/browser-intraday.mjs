// MOCK_PROVIDER integration against the isolated local FastAPI scenario.
import assert from 'node:assert/strict'
import { setTimeout as delay } from 'node:timers/promises'

const [browser, frontend, backend] = process.argv.slice(2)
const pages = await (await fetch(browser + '/json')).json()
const page = pages.find(item => item.type === 'page' && item.url === 'about:blank')
const socket = new WebSocket(page.webSocketDebuggerUrl)
await new Promise((resolve, reject) => {
  socket.addEventListener('open', resolve, { once: true })
  socket.addEventListener('error', reject, { once: true })
})
const pending = new Map()
const responses = []
const requests = []
const errors = []
let id = 0
socket.addEventListener('message', event => {
  const message = JSON.parse(event.data)
  if (pending.has(message.id)) {
    pending.get(message.id)(message)
    pending.delete(message.id)
  }
  if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails.text)
  if (message.method === 'Network.requestWillBeSent') requests.push(message.params.request.url)
  if (message.method === 'Network.responseReceived') responses.push(message.params)
})

async function call(method, params = {}) {
  const requestId = ++id
  const reply = new Promise(resolve => pending.set(requestId, resolve))
  socket.send(JSON.stringify({ id: requestId, method, params }))
  const message = await reply
  if (message.error) throw new Error(message.error.message)
  return message.result
}

async function evaluate(expression) {
  const result = await call('Runtime.evaluate', { expression, returnByValue: true })
  assert.equal(result.exceptionDetails, undefined)
  return result.result.value
}

async function waitForQuote(code, occurrence, timeout) {
  const deadline = Date.now() + timeout
  const url = backend + '/api/v1/market/' + code + '/quote'
  while (Date.now() < deadline) {
    const response = responses.filter(item => item.response.url === url)[occurrence - 1]
    if (response) {
      assert.equal(response.response.status, 200)
      const { body } = await call('Network.getResponseBody', { requestId: response.requestId })
      return JSON.parse(body)
    }
    await delay(150)
  }
  throw new Error('Quote response missing for ' + code + ' #' + occurrence)
}

async function display(quote, sourceName, price, change) {
  await delay(250)
  const hero = await evaluate(`(() => {
    const el = document.querySelector('.quote-hero')
    return {symbol: el.dataset.symbol, text: el.innerText, price: el.querySelector('.hero-price').innerText}
  })()`)
  assert.equal(hero.symbol, quote.symbol)
  assert.equal(hero.price, price)
  assert.ok(hero.text.includes(sourceName))
  if (change) assert.ok(hero.text.includes(change))
  if (quote.as_of) {
    const pad = value => String(value).padStart(2, '0')
    const local = new Date(Date.parse(quote.as_of) + 8 * 3600_000)
    assert.ok(hero.text.includes(pad(local.getUTCHours()) + ':' + pad(local.getUTCMinutes())))
  }
  console.log(JSON.stringify({ quote, hero }))
}

try {
  await call('Page.enable')
  await call('Runtime.enable')
  await call('Network.enable')
  await call('Page.navigate', { url: frontend })
  const initial = await waitForQuote('600519', 1, 15_000)
  assert.equal(initial.source, 'sina_quote')
  assert.equal(initial.status, 'current')
  await display(initial, '新浪财经', '1,543.00', '+0.06%')

  // The same page waits for the production 60-second polling timer.
  const fallback = await waitForQuote('600519', 2, 72_000)
  assert.equal(fallback.source, 'tencent_quote')
  assert.ok(Date.parse(fallback.as_of) > Date.parse(initial.as_of))
  await display(fallback, '腾讯财经', '1,545.00', '+0.19%')

  const recovered = await waitForQuote('600519', 3, 72_000)
  assert.equal(recovered.source, 'sina_quote')
  await display(recovered, '新浪财经', '1,547.00', '+0.32%')

  await evaluate(`[...document.querySelectorAll('.watchlist button')].find(button => button.innerText.split(String.fromCharCode(10)).includes('000001')).click()`)
  const unavailable = await waitForQuote('000001', 1, 10_000)
  assert.equal(unavailable.status, 'unavailable')
  assert.equal(unavailable.source, null)
  assert.equal(unavailable.latest_price, null)
  await display(unavailable, '报价暂不可用', '—')
  assert.ok(requests.every(url => !/\/stocks\/[^/]+\/quote/.test(url)))
  assert.deepEqual(errors, [])
  console.log(JSON.stringify({ result: 'PASS', type: 'MOCK_PROVIDER', quoteRequests: requests.filter(url => url.endsWith('/quote')) }))
} finally {
  socket.close()
}
