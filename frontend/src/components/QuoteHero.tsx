import type { Quote } from '../types/stock'
import { displayTime, price, signed } from '../utils/format'
import { directionColor } from '../utils/market'
import type { MarketColors } from '../utils/market'

export function QuoteHero({ quote, colors }: { quote: Quote; colors: MarketColors }) {
  const index = quote.market === 'INDEX'
  return <section className="quote-hero" aria-label="核心行情" data-symbol={quote.symbol}>
    <div className="quote-heading"><span className="eyebrow"><span className="market-status-dot" />{index ? '境内市场指数' : '中国 A 股'} <span className="quote-exchange">{quote.exchange}</span></span><span className="mock-badge"><span className="mock-dot" /> MOCK DATA / 模拟数据</span></div>
    <div className="quote-center">
      <div className="instrument-title"><h1>{quote.name}</h1><span className="instrument-code mono">{quote.symbol}</span></div>
      <div className="price-row"><span className="hero-price mono">{price(quote.price)}</span><span className="price-unit">{index ? '点' : 'CNY / 元'}</span></div>
      <div className="quote-bottom"><div className="quote-change mono" style={{ color: directionColor(quote.change, colors) }}>
        <span className="change-direction" aria-hidden="true">{quote.change > 0 ? '↗' : quote.change < 0 ? '↘' : '−'}</span><span className="change-amount">{signed(quote.change)}</span><span className="change-percent">{signed(quote.change_pct)}%</span>
      </div><p className="quote-time">模拟行情快照 <span aria-hidden="true">·</span> {displayTime(quote.timestamp)} 北京时间</p></div>
    </div>
  </section>
}
