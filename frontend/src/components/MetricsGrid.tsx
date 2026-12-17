import { useState } from 'react'
import type { MarketQuote } from '../types/market'
import { compact, price } from '../utils/format'

export function MetricsGrid({ quote }: { quote: MarketQuote }) {
  const [selected, setSelected] = useState(0)
  const metrics = [
    [quote.price_status === 'live' ? '今开' : '开盘', price(quote.open)], ['前收', price(quote.prev_close)],
    ['最高', price(quote.high)], ['最低', price(quote.low)],
    ['成交量', compact(quote.volume, '股')], ['成交额', compact(quote.amount, '元')],
  ]
  const descriptions = [
    '行情源提供的开盘价。',
    '行情源提供的昨收，用于计算涨跌额与涨跌幅。',
    '报价所属交易日最高价。',
    '报价所属交易日最低价。',
    '交易日累计成交数量，单位为股。',
    '交易日累计成交金额，单位为人民币元。',
  ]
  return <section id="market-metrics" tabIndex={-1} className="metrics-section" aria-label="行情摘要" data-symbol={quote.symbol}><div className="section-heading"><h2>行情摘要</h2><span>人民币 / 成交量单位：股</span></div>
    <dl className="metrics-grid">{metrics.map(([label, value], index) => <div key={label} className={`metric-item metric-item-${index + 1}${selected === index ? ' metric-selected' : ''}`}><dt><button className="metric-select" aria-pressed={selected === index} aria-describedby="metric-description" onClick={() => setSelected(index)}>{label}<span aria-hidden="true">↗</span></button></dt><dd className="mono">{value}</dd></div>)}</dl>
    <p className="metric-description" id="metric-description" aria-live="polite"><span>{metrics[selected][0]}</span>{descriptions[selected]}</p>
  </section>
}
