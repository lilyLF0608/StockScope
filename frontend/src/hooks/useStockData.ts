import { useEffect, useState } from 'react'
import { getHistory, getQuote } from '../services/api'
import type { HistoryResponse, Quote } from '../types/stock'

interface Snapshot { key: string; quote: Quote; history: HistoryResponse }

export function useStockData(symbol: string, range: HistoryResponse['range']) {
  const key = `${symbol}:${range}`
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [state, setState] = useState({ key: '', loading: true, error: '' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setState({ key, loading: true, error: '' })
    Promise.all([getQuote(symbol, controller.signal), getHistory(symbol, range, controller.signal)])
      .then(([quote, history]) => {
        if (controller.signal.aborted) return
        if (quote.symbol !== symbol || history.symbol !== symbol || history.range !== range) {
          throw new Error('行情数据标的或周期不一致，请重试。')
        }
        setSnapshot({ key, quote, history })
        setState({ key, loading: false, error: '' })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setState({ key, loading: false, error: error instanceof Error ? error.message : '行情加载失败，请重试。' })
      })
    return () => controller.abort()
  }, [symbol, range, key, attempt])

  const current = state.key === key
  const loading = !current || state.loading
  return {
    data: !loading && !state.error && snapshot?.key === key ? snapshot : null,
    loading,
    error: current ? state.error : '',
    retry: () => setAttempt(value => value + 1),
  }
}
