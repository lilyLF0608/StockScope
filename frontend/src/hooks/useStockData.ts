import { useEffect, useRef, useState } from 'react'
import { getMarketEnvironment, getMarketEvents, getMarketHistory, getMarketQuote, getWatchlistQuotes } from '../services/api'
import { supportsMarket, type Interval } from '../types/market'
import { isLatestRequest } from '../utils/requestGuard'

interface Result<T> {
  key: string
  data?: T
  error?: string
}

function useMarketRequest<T>(
  key: string, enabled: boolean, load: (signal: AbortSignal) => Promise<T>,
  dependencies: [string, Interval | null, number], poll = false, refreshAt?: string | null,
) {
  const [result, setResult] = useState<Result<T>>()
  const latestRequestId = useRef(0)
  const [symbol, interval, attempt] = dependencies
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    const run = async () => {
      const requestId = ++latestRequestId.current
      try {
        const data = await load(controller.signal)
        if (isLatestRequest(requestId, latestRequestId.current, controller.signal.aborted)) {
          setResult({ key, data })
        }
      } catch (error) {
        if (isLatestRequest(requestId, latestRequestId.current, controller.signal.aborted)) {
          setResult({ key, error: error instanceof Error ? error.message : '行情暂不可用' })
        }
      } finally {
        if (poll && isLatestRequest(requestId, latestRequestId.current, controller.signal.aborted)) {
          timer = setTimeout(run, 60_000)
        }
      }
    }
    void run()
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [key, enabled, symbol, interval, attempt, poll, refreshAt])
  const current = enabled && result?.key === key ? result : undefined
  return { data: current?.data, error: current?.error, loading: enabled && !current }
}

export function useStockData(symbol: string, interval: Interval, active: boolean) {
  const [attempt, setAttempt] = useState(0)
  const supported = supportsMarket(symbol)
  const enabled = active && supported
  const code = symbol.replace(/^(SH|SZ)/, '')
  const quote = useMarketRequest(`${symbol}:${attempt}`, enabled, async signal => {
    const result = await getMarketQuote(symbol, signal)
    if (result.symbol !== code) throw new Error('报价标的与请求不一致')
    return result
  }, [symbol, null, attempt], true)
  const history = useMarketRequest(`${symbol}:${interval}:${attempt}`, enabled, async signal => {
    const result = await getMarketHistory(symbol, interval, signal)
    if (result.symbol !== code || result.interval !== interval) throw new Error('K 线标的或周期与请求不一致')
    return result
  }, [symbol, interval, attempt], interval === '5m', interval === '1d' ? quote.data?.as_of : undefined)
  const events = useMarketRequest(`${symbol}:events:${interval}:${attempt}`, enabled, signal => getMarketEvents(symbol, interval, signal), [symbol, interval, attempt])
  return { quote, history, events, supported, retry: () => setAttempt(value => value + 1) }
}

export function useMarketOverview(active: boolean, stockSymbols: string[]) {
  const environment = useMarketRequest('environment', active, getMarketEnvironment, ['', null, 0])
  const key = stockSymbols.join(',')
  const watchlist = useMarketRequest(key, active, signal => getWatchlistQuotes(stockSymbols, signal), [key, null, 0], true)
  return { environment, watchlist }
}
