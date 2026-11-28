import type { Quote } from '../types/stock'
import { compact, price } from '../utils/format'

export function MetricsGrid({ quote }: { quote: Quote }) {
  const metrics = [
    ['今开', price(quote.open)], ['昨收', price(quote.prev_close)],
    ['最高', price(quote.high)], ['最低', price(quote.low)],
    ['成交量', compact(quote.volume, '股')], ['成交额', compact(quote.turnover, '元')],
    ['市盈率 PE', quote.market === 'INDEX' ? '—' : price(quote.pe)],
    ['总市值', quote.market === 'INDEX' ? '—' : compact(quote.market_cap, '元')],
  ]
  return <section className="metrics-section" aria-label="行情指标"><div className="section-heading"><h2>行情概览</h2><span>{quote.market === 'INDEX' ? '指数点数 / 模拟成交数据' : '人民币 / 成交量单位：股'}</span></div>
    <dl className="metrics-grid">{metrics.map(([label, value]) => <div key={label}><dt>{label}</dt><dd className="mono">{value}</dd></div>)}</dl>
  </section>
}
