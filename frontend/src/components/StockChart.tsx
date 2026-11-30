import { useEffect, useRef, useState } from 'react'
import {
  AreaSeries, CandlestickSeries, HistogramSeries, ColorType, CrosshairMode,
  createChart, isBusinessDay, isUTCTimestamp, LineStyle,
} from 'lightweight-charts'
import type { IChartApi, ISeriesApi, Time, UTCTimestamp, MouseEventParams } from 'lightweight-charts'
import type { HistoryPoint, HistoryResponse } from '../types/stock'
import type { MarketColors } from '../utils/market'
import { directionColor } from '../utils/market'
import { compact, displayTime, price } from '../utils/format'
import type { ChartType } from './ChartToolbar'

function chartTime(value: string): Time {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : Math.floor(Date.parse(value) / 1000) as UTCTimestamp
}

function timeKey(value: Time): string {
  if (isBusinessDay(value)) return `${value.year}-${String(value.month).padStart(2, '0')}-${String(value.day).padStart(2, '0')}`
  return String(value)
}

function timeLabel(value: Time): string {
  return isUTCTimestamp(value) ? displayTime(new Date(value * 1000).toISOString()) : timeKey(value)
}

interface ChartInstance {
  chart: IChartApi
  area: ISeriesApi<'Area'>
  candles: ISeriesApi<'Candlestick'>
  volume: ISeriesApi<'Histogram'>
}

const EMPTY: HistoryPoint[] = []

export function StockChart({ history, type, colors, loading, change = 0, onRetry }: {
  history?: HistoryResponse; type: ChartType; colors: MarketColors; loading: boolean; change?: number; onRetry: () => void
}) {
  const container = useRef<HTMLDivElement>(null)
  const instance = useRef<ChartInstance | null>(null)
  const lookup = useRef(new Map<string, HistoryPoint>())
  const [hovered, setHovered] = useState<HistoryPoint | null>(null)
  const [chartError, setChartError] = useState('')
  const [generation, setGeneration] = useState(0)
  const points = history?.points ?? EMPTY
  const current = hovered ?? points.at(-1)

  useEffect(() => {
    const element = container.current
    if (!element) return
    let chart: IChartApi | null = null
    let observer: ResizeObserver | null = null
    let crosshair: ((param: MouseEventParams<Time>) => void) | null = null
    try {
      const theme = getComputedStyle(element)
      const token = (name: string) => theme.getPropertyValue(name).trim()
      chart = createChart(element, {
        width: Math.max(element.clientWidth, 1), height: Math.max(element.clientHeight, 300),
        layout: { background: { type: ColorType.Solid, color: token('--chart-bg') }, textColor: token('--muted'),
          fontFamily: '-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif', fontSize: 11,
          attributionLogo: true, panes: { separatorColor: token('--line'), separatorHoverColor: token('--surface-hover'), enableResize: false } },
        grid: { vertLines: { color: token('--chart-grid-vertical') }, horzLines: { color: token('--chart-grid-horizontal') } },
        crosshair: { mode: CrosshairMode.Normal, vertLine: { color: token('--chart-crosshair'), width: 1, style: LineStyle.Dashed, labelBackgroundColor: token('--surface-hover') },
          horzLine: { color: token('--chart-crosshair'), width: 1, style: LineStyle.Dashed, labelBackgroundColor: token('--surface-hover') } },
        rightPriceScale: { borderColor: token('--line'), minimumWidth: 72, scaleMargins: { top: 0.12, bottom: 0.08 } },
        timeScale: { borderColor: token('--line'), timeVisible: true, secondsVisible: false, rightOffset: 3, barSpacing: 9, minBarSpacing: 0.5,
          tickMarkFormatter: (time: Time) => isUTCTimestamp(time) ? timeLabel(time).slice(-5) : timeKey(time).slice(5) },
        localization: { locale: 'zh-CN', timeFormatter: timeLabel },
        handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
        handleScale: { mouseWheel: true, pinch: true, axisPressedMouseMove: true },
      })
      const area = chart.addSeries(AreaSeries, { lineWidth: 2, priceLineVisible: true, priceLineWidth: 1, priceLineStyle: LineStyle.Dashed,
        crosshairMarkerVisible: true, crosshairMarkerRadius: 4, crosshairMarkerBorderWidth: 2,
        crosshairMarkerBorderColor: token('--text'), crosshairMarkerBackgroundColor: token('--blue'),
        priceFormat: { type: 'price', precision: 2, minMove: 0.01 } }, 0)
      const candles = chart.addSeries(CandlestickSeries, { visible: false, borderVisible: false, wickVisible: true,
        priceLineVisible: true, priceLineWidth: 1, priceLineStyle: LineStyle.Dashed, priceFormat: { type: 'price', precision: 2, minMove: 0.01 } }, 0)
      const volume = chart.addSeries(HistogramSeries, { priceFormat: { type: 'volume' }, priceLineVisible: false, lastValueVisible: false }, 1)
      chart.panes()[0].setStretchFactor(4)
      chart.panes()[1].setStretchFactor(1)
      volume.priceScale().applyOptions({ scaleMargins: { top: 0.15, bottom: 0 } })
      crosshair = param => setHovered(param.time === undefined ? null : lookup.current.get(timeKey(param.time)) ?? null)
      chart.subscribeCrosshairMove(crosshair)
      instance.current = { chart, area, candles, volume }
      observer = new ResizeObserver(entries => {
        const rect = entries[0]?.contentRect
        if (rect && rect.width > 0 && rect.height > 0) {
          chart?.resize(Math.floor(rect.width), Math.floor(rect.height))
          chart?.timeScale().fitContent()
        }
      })
      observer.observe(element)
    } catch {
      setChartError('图表初始化失败，请重新加载图表。')
    }
    return () => {
      observer?.disconnect()
      if (chart && crosshair) chart.unsubscribeCrosshairMove(crosshair)
      chart?.remove()
      instance.current = null
    }
  }, [generation])

  useEffect(() => {
    const active = instance.current
    if (!active) return
    try {
      lookup.current = new Map(points.map(point => [timeKey(chartTime(point.time)), point]))
      active.area.setData(points.map(point => ({ time: chartTime(point.time), value: point.close })))
      active.candles.setData(points.map(point => ({ ...point, time: chartTime(point.time) })))
      active.chart.timeScale().fitContent()
      active.chart.timeScale().applyOptions({ timeVisible: history?.range === '1D' })
      setHovered(null)
      setChartError('')
    } catch {
      setChartError('图表数据格式异常，请重新请求行情。')
    }
  }, [points, history?.range, generation])

  useEffect(() => {
    const active = instance.current
    if (!active) return
    const blue = getComputedStyle(container.current!).getPropertyValue('--blue').trim()
    active.area.applyOptions({ visible: type === 'area', lineColor: blue, priceLineColor: blue,
      topColor: `${blue}52`, bottomColor: `${blue}00` })
    active.candles.applyOptions({ visible: type === 'candles', upColor: colors.up, downColor: colors.down,
      wickUpColor: colors.up, wickDownColor: colors.down })
    active.volume.setData(points.map(point => ({ time: chartTime(point.time), value: point.volume,
      color: `${directionColor(point.close - point.open, colors)}A6` })))
  }, [colors, type, points, change, generation])

  return <div className="stock-chart" aria-label="专业行情图表" aria-busy={loading} data-range={history?.range} data-points={points.length}>
    <div className="chart-legend" aria-live="off" data-hovered={hovered !== null}>
      <span className="legend-state"><span aria-hidden="true" />{hovered ? '游标数据' : '末点数据'}</span>
      <span className="legend-time mono">{current ? displayTime(current.time) : '—'}</span>
      {([['开', current?.open], ['高', current?.high], ['低', current?.low], ['收', current?.close]] as const).map(([label, value]) =>
        <span key={label}>{label} <b className="mono" style={label === '收' && current ? { color: directionColor(current.close - current.open, colors) } : undefined}>{price(value)}</b></span>)}
      <span>量 <b className="mono">{compact(current?.volume, '股')}</b></span>
    </div>
    <div className="chart-canvas" ref={container} data-testid="chart-canvas" />
    {(loading || chartError || !points.length) && <div className="chart-overlay" role={chartError ? 'alert' : 'status'}>
      {loading ? <><span className="spinner" />正在加载行情图表…</> : chartError ? <><span>{chartError}</span><button className="text-button" onClick={() => { setChartError(''); setGeneration(value => value + 1); onRetry() }}>重试</button></> : <><span>暂无可展示的历史行情</span><button className="text-button" onClick={onRetry}>重新加载</button></>}
    </div>}
    <div className="chart-caption"><span>成交量（股） · 北京时间</span><span>滚轮缩放 · 拖动平移</span></div>
  </div>
}
