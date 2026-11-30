import { useEffect, useRef, useState } from 'react'
import { getQuote } from '../services/api'
import type { Quote } from '../types/stock'
import type { MarketColors } from '../utils/market'
import { directionColor } from '../utils/market'
import { price, signed } from '../utils/format'

// Preset identities only. Quote values are fetched from FastAPI.
const presets = [
  ['SZ399001', '深证成指'], ['SH000001', '上证指数'], ['600519', '贵州茅台'],
  ['300750', '宁德时代'], ['601318', '中国平安'], ['000333', '美的集团'], ['000001', '平安银行'],
]

export function Watchlist({ symbol, pending, quote, colors, onSelect }: { symbol?: string; pending?: string; quote?: Quote; colors: MarketColors; onSelect: (symbol: string) => void }) {
  const [quotes, setQuotes] = useState<Record<string, Quote>>({})
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const strip = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setFailed(false)
    const presetSymbols = presets.map(([code]) => code)
    Promise.allSettled(presetSymbols.filter(code => code !== quote?.symbol).map(code => getQuote(code, controller.signal)))
      .then(results => {
        if (controller.signal.aborted) return
        const next: Record<string, Quote> = quote ? { [quote.symbol]: quote } : {}
        results.forEach(result => { if (result.status === 'fulfilled') next[result.value.symbol] = result.value })
        setQuotes(next)
        setLoading(false)
        setFailed(results.some(result => result.status === 'rejected'))
      })
    return () => controller.abort()
  }, [quote?.symbol, quote, attempt])

  useEffect(() => {
    const list = strip.current
    const selected = list?.querySelector<HTMLElement>(`[data-symbol="${pending ?? symbol}"]`)
    if (!list || !selected) return
    const bounds = list.getBoundingClientRect()
    const item = selected.getBoundingClientRect()
    if (item.left < bounds.left || item.right > bounds.right) {
      list.scrollTo({ left: list.scrollLeft + item.left - bounds.left - (list.clientWidth - item.width) / 2,
        behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' })
    }
  }, [symbol, pending])

  const visibleQuotes = quote ? { ...quotes, [quote.symbol]: quote } : quotes
  return <section className="watchlist-section" aria-label="自选股行情"><div className="section-heading"><div><span className="section-kicker">WATCHLIST</span><h2>市场关注</h2></div><span>预设标的 <span className="watchlist-count">07</span></span></div>
    <div className="watchlist" role="group" aria-label="七个预设标的" ref={strip}>{presets.map(([code, name]) => {
      const item = visibleQuotes[code]
      return <button key={code} data-symbol={code} onClick={() => onSelect(code)} aria-busy={pending === code}
        aria-pressed={symbol === code} aria-label={`切换${name}`} className={pending === code ? 'pending' : ''}>
        <span className="watchlist-name">{name}</span><span className="watchlist-meta"><span className="watchlist-symbol mono">{code}</span><span className="watchlist-status">{pending === code ? '切换中' : symbol === code ? '当前' : item?.market === 'INDEX' ? '指数' : 'A 股'}</span></span>
        {item ? <><strong className="watchlist-price mono">{price(item.price)} <small>{item.market === 'INDEX' ? '点' : ''}</small></strong>
          <span className="watchlist-change mono" style={{ color: directionColor(item.change, colors) }}>{signed(item.change)} / {signed(item.change_pct)}%</span></>
          : <><strong className={`watchlist-price mono${loading ? ' skeleton' : ''}`} aria-label={loading ? '行情加载中' : '行情不可用'}>—</strong><span className="watchlist-change">{loading ? '加载中' : '暂不可用'}</span></>}
      </button>
    })}</div>
    <div className="watchlist-footnote"><span>{loading ? '正在同步模拟报价' : failed ? '部分模拟报价未能加载' : '模拟报价 · 点击标的切换'}<span className="watchlist-scroll-hint"> · 左右滑动查看更多</span></span>{failed && <button className="text-button watchlist-retry" onClick={() => setAttempt(value => value + 1)}>重试行情带</button>}</div>
  </section>
}
