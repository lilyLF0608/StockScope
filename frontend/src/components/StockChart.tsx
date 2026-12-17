import { useEffect, useRef, useState } from 'react'
import {
  CandlestickSeries, HistogramSeries, LineSeries, ColorType, CrosshairMode,
  createChart, createSeriesMarkers,
} from 'lightweight-charts'
import type { SeriesMarker, Time, UTCTimestamp } from 'lightweight-charts'
import type { Indicator, MarketBar, MarketHistory, MarketEvent } from '../types/market'
import type { MarketColors } from '../utils/market'
import { directionColor } from '../utils/market'
import { compact, displayTime, price } from '../utils/format'
import type { IndicatorGroup } from './ChartToolbar'

const dayFormat = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' })
const minuteFormat = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const lineColors = ['#f1bd61', '#6ad6ec', '#ba9ff8', '#f387aa']
const groups = {
  MA: ['ma5', 'ma10', 'ma20', 'ma60'],
  MACD: ['dif', 'dea', 'macd'],
  RSI: ['rsi6', 'rsi12', 'rsi24'],
} satisfies Record<IndicatorGroup, Indicator[]>
const empty: MarketBar[] = []

export interface MarketChartEvent {
  timestamp: string
  label: string
}

export function StockChart({ history, visible, colors, loading, error, onRetry, events }: {
  history?: MarketHistory
  visible: Record<IndicatorGroup, boolean>
  colors: MarketColors
  loading: boolean
  error?: string
  onRetry: () => void
  events?: readonly MarketEvent[]
}) {
  const container = useRef<HTMLDivElement>(null)
  const [hovered, setHovered] = useState<MarketBar | null>(null)
  const points = history?.items ?? empty
  const current = hovered && points.some(point => point.timestamp === hovered.timestamp && point.symbol === hovered.symbol) ? hovered : points.at(-1)
  const daily = history?.interval === '1d'
  const indicatorBar = current && !current.is_complete && current.timestamp === points.at(-1)?.timestamp
    ? [...points].reverse().find(point => point.is_complete)
    : current

  useEffect(() => {
    const element = container.current
    if (!element || !points.length) return
    const style = getComputedStyle(element)
    const color = (token: string) => style.getPropertyValue(token).trim()
    const toTime = (stamp: string): Time => daily ? dayFormat.format(new Date(stamp)) :
      Math.floor(Date.parse(stamp) / 1000) as UTCTimestamp
    const chart = createChart(element, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: color('--chart-bg') }, textColor: color('--muted'),
        attributionLogo: true, panes: { separatorColor: color('--line'), enableResize: true } },
      grid: { vertLines: { color: color('--chart-grid-vertical') }, horzLines: { color: color('--chart-grid-horizontal') } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { minimumWidth: 68, borderColor: color('--line') },
      timeScale: { timeVisible: !daily, secondsVisible: false, borderColor: color('--line'),
        tickMarkFormatter: (time: Time) => typeof time === 'number' ? minuteFormat.format(new Date(time * 1000)) : null },
      localization: { locale: 'zh-CN', timeFormatter: (time: Time) => typeof time === 'number'
        ? displayTime(new Date(time * 1000).toISOString()) : String(typeof time === 'string' ? time : dayFormat.format(new Date(Date.UTC(time.year, time.month - 1, time.day)))) },
    })
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: colors.up, downColor: colors.down, wickUpColor: colors.up, wickDownColor: colors.down, borderVisible: false,
    })
    candles.setData(points.map(({ timestamp, open, high, low, close }) => ({ time: toTime(timestamp), open, high, low, close })))
    const volume = chart.addSeries(HistogramSeries, { priceFormat: { type: 'volume' }, priceLineVisible: false }, 1)
    volume.setData(points.map(point => ({ time: toTime(point.timestamp), value: point.volume,
      color: directionColor(point.close - point.open, colors) })))
    chart.panes()[0].setStretchFactor(4)
    chart.panes()[1].setStretchFactor(1)
    let nextPane = 2
    for (const group of ['MA', 'MACD', 'RSI'] as const) {
      if (!visible[group]) continue
      const pane = group === 'MA' ? 0 : nextPane++
      groups[group].forEach((key, index) => {
        const options = { title: key.toUpperCase(), priceLineVisible: false, lastValueVisible: false }
        const series = key === 'macd'
          ? chart.addSeries(HistogramSeries, { ...options, color: lineColors[index] }, pane)
          : chart.addSeries(LineSeries, { ...options, color: lineColors[index], lineWidth: 1 }, pane)
        series.setData(points.map(point => {
          const time = toTime(point.timestamp)
          const value = point.indicators?.[key]
          return value == null ? { time } : { time, value }
        }))
      })
      if (pane) chart.panes()[pane].setStretchFactor(1.5)
    }
    const byTime = new Map(points.map(point => [String(toTime(point.timestamp)), point]))
    const dailyEvents = daily && history?.coverage === 'available' ? events ?? [] : []
    const markers = dailyEvents.filter(event =>
      event.status === 'available' && event.symbol === history?.symbol &&
      event.evidence?.interval === '1d' && event.evidence.is_complete === 1 &&
      (event.evidence.direction === 'up' || event.evidence.direction === 'down') &&
      event.event_type.endsWith(event.evidence.direction === 'up' ? '_up' : '_down') &&
      points.some(point => point.timestamp === event.timestamp && point.is_complete && point.source === event.source),
    ).map((event): SeriesMarker<Time> => ({
      time: toTime(event.timestamp), text: event.event_type.replace('volume_up', '放量上涨').replace('volume_down', '放量下跌').replace('volume_shrink_up', '缩量上涨').replace('volume_shrink_down', '缩量下跌').replace('limit_up', '涨停').replace('limit_down', '跌停'), color: color('--blue'), position: 'aboveBar', shape: 'circle',
    })).filter(marker => byTime.has(String(marker.time))).sort((left, right) => String(left.time).localeCompare(String(right.time)))
    if (markers.length) createSeriesMarkers(candles, markers)
    chart.subscribeCrosshairMove(({ time, seriesData }) => {
      const candle = seriesData.get(candles)
      const shares = seriesData.get(volume)
      const bar = time == null ? undefined : byTime.get(typeof time === 'object' ?
        dayFormat.format(new Date(Date.UTC(time.year, time.month - 1, time.day))) : String(time))
      setHovered(bar && candle && shares ? { ...bar, ...candle, volume: 'value' in shares ? shares.value : bar.volume } : null)
    })
    chart.timeScale().fitContent()
    if (points.length > 100) chart.timeScale().setVisibleLogicalRange({ from: points.length - 100, to: points.length + 2 })
    return () => chart.remove()
  }, [points, daily, history, colors, visible, events])

  return <div className="stock-chart" aria-label="专业行情图表" aria-busy={loading} data-symbol={history?.symbol}
    data-interval={history?.interval} data-points={points.length}>
    <div className="chart-legend" data-hovered={hovered !== null}>
      <span className="legend-time mono">{current ? (daily ? dayFormat.format(new Date(current.timestamp)) : displayTime(current.timestamp)) : '—'}</span>
      {(['open', 'high', 'low', 'close'] as const).map((key, index) =>
        <span key={key}>{['开', '高', '低', '收'][index]} <b data-value={key} className="mono">{price(current?.[key])}</b></span>)}
      <span>量 <b className="mono" data-volume={current?.volume}>{compact(current?.volume, '股')}</b></span>
      {current && !current.is_complete && <span>未收盘</span>}
    </div>
    <div className="chart-indicators">
      {indicatorBar && indicatorBar !== current && <span>指标截至 {daily ? dayFormat.format(new Date(indicatorBar.timestamp)) : displayTime(indicatorBar.end_at)}</span>}
      {(['MA', 'MACD', 'RSI'] as const).filter(group => visible[group]).map(group =>
        <div key={group} data-indicator={group}>{groups[group].map((key, index) =>
          <span key={key} style={{ color: lineColors[index] }}>{key.toUpperCase()} <b data-value={key}>{price(indicatorBar?.indicators?.[key])}</b></span>)}</div>)}
    </div>
    <div className={`chart-canvas${visible.MACD || visible.RSI ? ' chart-canvas-expanded' : ''}`} ref={container} data-testid="chart-canvas" />
    {(loading || error || !points.length) && <div className="chart-overlay" role={error ? 'alert' : 'status'}>
      {loading ? '正在加载行情图表…' : <>{error ?? '该区间暂无历史行情'} <button className="text-button" onClick={onRetry}>重新加载</button></>}
    </div>}
    <div className="chart-caption"><span>成交量（股） · 北京时间</span><span>滚轮缩放 · 拖动平移</span></div>
  </div>
}
