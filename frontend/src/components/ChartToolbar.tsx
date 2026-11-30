import type { HistoryResponse } from '../types/stock'

export type ChartType = 'area' | 'candles'
const ranges: { value: HistoryResponse['range']; label: string }[] = [
  { value: '1D', label: '分时' }, { value: '5D', label: '5日' }, { value: '1M', label: '1月' }, { value: '1Y', label: '1年' },
]

export function ChartToolbar({ range, onRange, type, onType }: {
  range: HistoryResponse['range']; onRange: (range: HistoryResponse['range']) => void;
  type: ChartType; onType: (type: ChartType) => void;
}) {
  return <><div className="chart-heading"><div><span className="section-kicker">PRICE & VOLUME</span><h2>价格走势</h2></div><a className="metrics-entry" href="#market-metrics" aria-label="查看八项行情指标">行情指标 <span className="mono">08</span><span aria-hidden="true">↗</span></a></div><div className="chart-toolbar">
    <div className="periods" role="group" aria-label="行情周期">{ranges.map(item => <button key={item.value} aria-pressed={range === item.value}
      onClick={() => onRange(item.value)}>{item.label}</button>)}</div>
    <div className="chart-types" role="group" aria-label="图表类型">
      <button aria-pressed={type === 'area'} onClick={() => onType('area')}>面积图</button>
      <button aria-pressed={type === 'candles'} onClick={() => onType('candles')}>K 线</button>
    </div>
  </div></>
}
