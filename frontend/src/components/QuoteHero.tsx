import type { MarketQuote } from '../types/market'
import { displayTime, price, signed } from '../utils/format'
import { directionColor } from '../utils/market'
import type { MarketColors } from '../utils/market'
import { priceSourceLabel, priceStatusLabel } from '../utils/marketPrice'

export function QuoteHero({ quote, colors }: { quote: MarketQuote; colors: MarketColors }) {
  const { change, return_pct: pct } = quote
  const status = priceStatusLabel[quote.price_status]
  const session = { trading: '交易时段', off_hours: '非交易时段', closed: '休市', unknown: '交易日历状态未知' }[quote.session]
  const source = priceSourceLabel(quote.source)
  return <section className="quote-hero" aria-label="核心行情" data-symbol={quote.symbol}
    data-latest-price={quote.latest_price ?? ''} data-as-of={quote.as_of ?? ''} data-fetched-at={quote.fetched_at ?? ''}>
    <div className="quote-heading"><span className="eyebrow">中国 A 股 <span className="quote-exchange">{quote.exchange}</span></span><span className="mock-badge" data-testid="quote-status">{status} · {session}</span></div>
    <div className="quote-center">
      <div className="instrument-title"><h1>{quote.name ?? quote.symbol}</h1><span className="instrument-code mono">{quote.symbol}</span></div>
      <div className="price-row"><span className="hero-price mono">{price(quote.latest_price)}</span><span className="price-unit">CNY / 元</span></div>
      <div className="quote-bottom"><div className="quote-change mono" style={{ color: directionColor(change ?? 0, colors) }}>
        <span className="change-amount">{change == null ? '—' : signed(change)}</span><span className="change-percent">{pct == null ? '—' : `${signed(pct)}%`}</span>
      </div><p className="quote-time">{source} · {quote.as_of ? `${displayTime(quote.as_of)} 北京时间` : (quote.trade_date ?? '交易日期未知')} · 停牌状态未知</p></div>
    </div>
  </section>
}
