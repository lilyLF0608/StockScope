import { useState } from 'react'
import type { Quote } from '../types/stock'
import { compact, price } from '../utils/format'

export function MetricsGrid({ quote }: { quote: Quote }) {
  const [selected, setSelected] = useState(0)
  const metrics = [
    ['今开', price(quote.open)], ['昨收', price(quote.prev_close)],
    ['最高', price(quote.high)], ['最低', price(quote.low)],
    ['成交量', compact(quote.volume, '股')], ['成交额', compact(quote.turnover, '元')],
    ['市盈率 PE', quote.market === 'INDEX' ? '—' : price(quote.pe)],
    ['总市值', quote.market === 'INDEX' ? '—' : compact(quote.market_cap, '元')],
  ]
  const descriptions = [
    '本模拟交易日的开盘价，与 API 今开字段一致。',
    '上一模拟交易日收盘价，是涨跌额与涨跌幅的比较基准。',
    '本模拟交易日最高价。',
    '本模拟交易日最低价。',
    '本模拟交易日累计成交数量，单位为股，不换算为手。',
    '本模拟交易日累计成交金额，单位为人民币元。',
    quote.market === 'INDEX' ? '指数市盈率不适用，显示为 —。' : '直接展示 API 返回的模拟市盈率，不在前端计算。',
    quote.market === 'INDEX' ? '指数总市值不适用，显示为 —。' : '直接展示 API 返回的模拟总市值，单位为人民币元。',
  ]
  return <section id="market-metrics" tabIndex={-1} className="metrics-section" aria-label="行情摘要" data-symbol={quote.symbol}><div className="section-heading"><div><span className="section-kicker">MARKET SNAPSHOT</span><h2>行情摘要</h2></div><span>{quote.market === 'INDEX' ? '指数点数 / 模拟成交数据' : '人民币 / 成交量单位：股'}</span></div>
    <dl className="metrics-grid">{metrics.map(([label, value], index) => <div key={label} className={`metric-item metric-item-${index + 1}${selected === index ? ' metric-selected' : ''}`}><dt><button className="metric-select" aria-pressed={selected === index} aria-describedby="metric-description" onClick={() => setSelected(index)}>{label}<span aria-hidden="true">↗</span></button></dt><dd className="mono">{value}</dd></div>)}</dl>
    <p className="metric-description" id="metric-description" aria-live="polite"><span>{metrics[selected][0]}</span>{descriptions[selected]}<small>MOCK / 模拟指标</small></p>
  </section>
}
