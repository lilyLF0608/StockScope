import type { Interval } from '../types/market'

export type IndicatorGroup = 'MA' | 'MACD' | 'RSI' | 'BOLL'
export const indicatorGroups: IndicatorGroup[] = ['MA', 'MACD', 'RSI', 'BOLL']

export function ChartToolbar({ interval, onInterval, visible, onToggle }: {
  interval: Interval
  onInterval: (value: Interval) => void
  visible: Record<IndicatorGroup, boolean>
  onToggle: (value: IndicatorGroup) => void
}) {
  return <>
    <div className="chart-heading"><h2>价格走势</h2></div>
    <div className="chart-toolbar">
      <div className="periods" role="group" aria-label="行情周期">
        <button aria-pressed={interval === '1d'} onClick={() => onInterval('1d')}>日线</button>
        <button aria-pressed={interval === '5m'} onClick={() => onInterval('5m')}>5 分钟线</button>
      </div>
      <div className="chart-types" role="group" aria-label="技术指标">
        {indicatorGroups.map(group => <button key={group} aria-pressed={visible[group]} onClick={() => onToggle(group)}>{group}</button>)}
      </div>
    </div>
  </>
}
