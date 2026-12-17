import { useEffect, useRef } from 'react'
import { supportsMarket, type MarketQuote, type PriceStatus } from '../types/market'
import type { Environment } from './MarketEnvironment'
import { price } from '../utils/format'
import { priceSourceLabel, priceStatusLabel } from '../utils/marketPrice'

const presets = [
  ['SZ399001', '深证成指'], ['SH000001', '上证指数'], ['600519', '贵州茅台'],
  ['300750', '宁德时代'], ['601318', '中国平安'], ['000333', '美的集团'], ['000001', '平安银行'],
]

export const watchlistStockSymbols = presets.map(([code]) => code).filter(supportsMarket)

export function Watchlist({ symbol, quotes, indexes, onSelect }: {
  symbol: string
  quotes: MarketQuote[]
  indexes: Environment['indexes']
  onSelect: (symbol: string) => void
}) {
  const strip = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const list = strip.current
    const item = list?.querySelector<HTMLElement>('button[aria-pressed="true"]')
    if (!list || !item) return
    const bounds = list.getBoundingClientRect()
    const selected = item.getBoundingClientRect()
    if (selected.left < bounds.left || selected.right > bounds.right) {
      list.scrollTo({ left: list.scrollLeft + selected.left - bounds.left })
    }
  }, [symbol])

  return <section className="watchlist-section" aria-label="自选股行情">
    <div className="section-heading"><h2>市场关注</h2></div>
    <div className="watchlist" role="group" aria-label="预设标的" ref={strip}>
      {presets.map(([code, name]) => {
        const quote = quotes.find(item => item.symbol === code)
        const index = indexes.find(item => item.symbol === code)
        const latestPrice = quote?.latest_price ?? index?.latest_close
        const tradeDate = quote?.trade_date ?? index?.trade_date
        const source = quote?.source ?? index?.source
        let status: PriceStatus = quote?.price_status ?? 'unavailable'
        if (index?.latest_close != null) status = index.status === 'available' ? 'recent_close' : 'historical'
        return <button key={code} data-symbol={code} data-price-status={status} onClick={() => onSelect(code)}
          aria-pressed={symbol === code} aria-label={`切换${name}`}>
          <span className="watchlist-name">{name}</span>
          <span className="watchlist-meta"><span className="watchlist-symbol mono">{code}</span>
            <span className="watchlist-status">{priceStatusLabel[status]}</span></span>
          <strong className="watchlist-price mono">{price(latestPrice)}</strong>
          {tradeDate && <small className="watchlist-price-meta">{tradeDate} · {priceSourceLabel(source ?? null)}</small>}
        </button>
      })}
    </div>
  </section>
}
