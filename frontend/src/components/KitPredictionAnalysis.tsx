import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { getKitPrediction, getKitPredictionIndex } from '../services/api'
import type { KitPredictionIndexItem, KitPredictionRecord, KitPredictionUsage } from '../types/stage4d'

const preferredCase = '300750.SZ|2026-11-20'
const formatPrice = (value?: number | null) => value == null ? '—' : value.toFixed(2)
const formatPercent = (value?: number | null) => value == null ? '—' : `${(value * 100).toFixed(2)}%`
const formatTime = (value?: string) => value ? new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'medium',
}).format(new Date(value)) + ' 北京时间' : '—'
const caseKey = (item: Pick<KitPredictionIndexItem, 'stock_code' | 'anchor_date'>) =>
  `${item.stock_code}|${item.anchor_date.slice(0, 10)}`

export function KitPredictionAnalysis({ activeStockCode }: { activeStockCode: string }) {
  const [index, setIndex] = useState<KitPredictionIndexItem[]>([])
  const [indexStatus, setIndexStatus] = useState<'loading' | 'available' | 'unavailable'>('loading')
  const [selectedCase, setSelectedCase] = useState('')
  const [usageType, setUsageType] = useState<KitPredictionUsage>('historical_replay')
  const [prediction, setPrediction] = useState<KitPredictionRecord | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [showPaths, setShowPaths] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    getKitPredictionIndex(controller.signal).then(result => {
      if (controller.signal.aborted) return
      const items = result.status === 'available' ? result.items : []
      setIndex(items)
      setIndexStatus(items.length ? 'available' : 'unavailable')
      const matching = items.filter(item => item.stock_code === activeStockCode)
      const next = activeStockCode === '300750.SZ' && items.some(item => caseKey(item) === preferredCase)
        ? preferredCase
        : caseKey(matching.at(-1) ?? items[0] ?? { stock_code: '', anchor_date: '' })
      setSelectedCase(next)
    }).catch(() => {
      if (!controller.signal.aborted) setIndexStatus('unavailable')
    })
    return () => controller.abort()
  }, [activeStockCode])

  const selected = useMemo(() => index.find(item => caseKey(item) === selectedCase), [index, selectedCase])

  useEffect(() => {
    if (!selected) {
      setPrediction(null)
      setLoading(false)
      setError('')
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setPrediction(null)
    setError('')
    getKitPrediction(selected.stock_code, selected.anchor_date.slice(0, 10), usageType, controller.signal)
      .then(result => {
        if (controller.signal.aborted) return
        if (result && (result.stock_code !== selected.stock_code || result.anchor_date.slice(0, 10) !== selected.anchor_date.slice(0, 10))) {
          throw new Error('预测结果的股票或 anchor 与所选案例不一致。')
        }
        setPrediction(result)
      })
      .catch(fetchError => {
        if (!controller.signal.aborted) setError(fetchError instanceof Error ? fetchError.message : 'KiT 历史预测读取失败。')
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [selected, usageType])

  const horizons = prediction ? [1, 5, 10, 20].map(step => {
    const point = prediction.median_path[step - 1]
    return { step, close: point?.close, return: point ? point.close / prediction.anchor_close - 1 : null }
  }) : []
  const actualClose = prediction?.actual_ohlcv?.map(day => day.close) ?? []
  const actualDates = prediction?.actual_ohlcv?.map(day => day.date) ?? []
  const adjusted = Boolean(prediction?.actual_data_provenance?.adjustment &&
    prediction.actual_data_provenance.adjustment === prediction.price_adjustment)

  return <section className="analysis-card kit-analysis" aria-label="KiT 模型预测分析">
    <div className="section-heading kit-analysis-heading">
      <div><span className="section-kicker">KIT FORECAST ARCHIVE</span><h2>KiT 模型预测分析</h2></div>
      <span className="kit-history-badge">历史回放，非实时预测</span>
    </div>
    <div className="kit-analysis-controls">
      <label>历史案例
        <select aria-label="选择 KiT 历史预测案例" value={selectedCase} onChange={event => setSelectedCase(event.target.value)}>
          {index.map(item => <option key={caseKey(item)} value={caseKey(item)}>
            {item.stock_name} · {item.stock_code} · {item.anchor_date.slice(0, 10)}
          </option>)}
        </select>
      </label>
      <label>数据视图
        <select aria-label="选择历史回放或事后评估" value={usageType}
          onChange={event => setUsageType(event.target.value as KitPredictionUsage)}>
          <option value="historical_replay">历史回放（不显示实际收益）</option>
          <option value="retrospective_evaluation">事后评估（显示真实行情）</option>
        </select>
      </label>
      <label className="kit-path-toggle"><input type="checkbox" checked={showPaths} onChange={event => setShowPaths(event.target.checked)} />显示 16 条原始路径</label>
    </div>

    {indexStatus === 'loading' && <p role="status" className="muted">正在读取已验收的 KiT 历史案例…</p>}
    {indexStatus === 'unavailable' && <div className="kit-empty-state" role="status">
      <strong>该股票暂无 KiT 历史预测结果</strong>
      <span>场内外综合研判的文本和行情分析仍可正常使用。</span>
    </div>}
    {loading && <p role="status" className="muted">正在校验并读取预测路径…</p>}
    {error && <p role="alert" className="kit-error">{error}</p>}
    {prediction && !loading && <>
      <p className="kit-usage-note">{prediction.availability_note} 路径上涨占比为未校准模型路径统计，不代表真实上涨概率。</p>
      <div className="kit-metadata-grid">
        <Meta label="股票 / Anchor" value={`${prediction.stock_name} · ${prediction.stock_code} · ${prediction.anchor_date.slice(0, 10)}`} />
        <Meta label="模型" value={`${prediction.model_name} · EMA step ${prediction.prediction_id ? '63000' : '—'}`} />
        <Meta label="Checkpoint SHA-256" value={prediction.checkpoint_hash} title={prediction.checkpoint_hash} mono />
        <Meta label="推理生成时间" value={formatTime(prediction.inference_generated_at)} />
        <Meta label="推理设备 / 精度" value={`${prediction.inference_device} · ${prediction.inference_precision.toUpperCase()}`} />
        <Meta label="路径 / 预测日" value={`${prediction.path_count} 条 · ${prediction.forecast_steps} 个交易日`} />
      </div>
      <div className="kit-forecast-summary">
        <div><span>Anchor 收盘</span><strong>{formatPrice(prediction.anchor_close)}</strong></div>
        {horizons.map(item => <div key={item.step}><span>{item.step} 日中位收盘</span>
          <strong>{formatPrice(item.close)}</strong><small>{formatPercent(item.return)}</small></div>)}
        <div><span>20 日 Q05 / Q95 收盘</span>
          <strong>{formatPrice(prediction.q05_path.at(-1)?.close)} – {formatPrice(prediction.q95_path.at(-1)?.close)}</strong>
          <small>后复权价格区间</small></div>
        <div><span>上涨路径占比</span><strong>{formatPercent(prediction.path_direction_fraction.up)}</strong>
          <small>未校准模型路径统计</small></div>
      </div>
      <div className="kit-chart-grid">
        <ChartPanel title="KiT 预测路径" subtitle={`${prediction.forecast_start_date} 至 ${prediction.forecast_end_date} · ${prediction.price_adjustment ?? '复权口径未知'}`}>
          <DistributionChart anchorDate={prediction.anchor_date.slice(0, 10)} anchorClose={prediction.anchor_close}
            dates={prediction.median_path.map(day => day.date)} median={prediction.median_path.map(day => day.close)}
            q05={prediction.q05_path.map(day => day.close)} q95={prediction.q95_path.map(day => day.close)}
            paths={showPaths ? prediction.predicted_ohlcv.map(path => path.daily.map(day => day.close)) : undefined} />
          <ChartLegend actual={false} paths={showPaths} />
        </ChartPanel>
        <ChartPanel title="历史预测与实际行情对照" subtitle={`${prediction.anchor_date.slice(0, 10)} Anchor → ${prediction.forecast_start_date} 至 ${prediction.forecast_end_date}`}>
          {usageType === 'retrospective_evaluation' && adjusted && prediction.actual_ohlcv ? <>
            <DistributionChart anchorDate={prediction.anchor_date.slice(0, 10)} anchorClose={prediction.anchor_close}
              dates={prediction.median_path.map(day => day.date)} median={prediction.median_path.map(day => day.close)}
              q05={prediction.q05_path.map(day => day.close)} q95={prediction.q95_path.map(day => day.close)}
              actualDates={actualDates} actual={actualClose} />
            <ChartLegend actual paths={false} />
            <p className="kit-data-note">预测与实际均为 {prediction.price_adjustment} 价格口径。实际行情来源：{prediction.actual_data_provenance?.source}。</p>
            <div className="kit-realized-returns">{Object.entries(prediction.actual_return ?? {}).map(([step, value]) =>
              <span key={step}>{step} 日实际收益 <b>{formatPercent(value)}</b></span>)}</div>
          </> : <div className="kit-comparison-empty" role="status">
            <strong>实际未来行情未载入</strong>
            <span>历史回放默认只展示 anchor 当时的预测信息。切换到「事后评估」后，才会按相同复权口径叠加真实收盘价。</span>
          </div>}
        </ChartPanel>
      </div>
    </>}
  </section>
}

function Meta({ label, value, title, mono = false }: { label: string; value: string; title?: string; mono?: boolean }) {
  return <div className="kit-meta-item"><span>{label}</span><strong className={mono ? 'mono' : undefined} title={title}>{value}</strong></div>
}

function ChartPanel({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return <section className="kit-chart-panel"><div className="kit-chart-title"><div><h3>{title}</h3><p>{subtitle}</p></div></div>{children}</section>
}

function ChartLegend({ actual, paths }: { actual: boolean; paths: boolean }) {
  return <div className="kit-chart-legend"><span><i className="kit-legend-band" />Q05–Q95 区间</span>
    <span><i className="kit-legend-median" />预测中位数</span>
    {actual && <span><i className="kit-legend-actual" />实际收盘</span>}
    {paths && <span><i className="kit-legend-paths" />16 条原始路径</span>}
    <span className="kit-anchor-key"><i />Anchor</span></div>
}

function DistributionChart({ anchorDate, anchorClose, dates, median, q05, q95, paths, actualDates, actual }: {
  anchorDate: string
  anchorClose: number
  dates: string[]
  median: number[]
  q05: number[]
  q95: number[]
  paths?: number[][]
  actualDates?: string[]
  actual?: number[]
}) {
  const allValues = [anchorClose, ...median, ...q05, ...q95, ...(paths?.flat() ?? []), ...(actual ?? [])]
  const low = Math.min(...allValues)
  const high = Math.max(...allValues)
  const padding = Math.max((high - low) * 0.12, Math.abs(high) * 0.01, 0.1)
  const min = low - padding
  const max = high + padding
  const width = 900
  const height = 310
  const margin = { left: 72, right: 18, top: 18, bottom: 35 }
  const plotWidth = width - margin.left - margin.right
  const plotHeight = height - margin.top - margin.bottom
  const points = dates.length + 1
  const x = (index: number) => margin.left + plotWidth * index / Math.max(points - 1, 1)
  const y = (value: number) => margin.top + (max - value) / (max - min) * plotHeight
  const medianFull = [anchorClose, ...median]
  const q05Full = [anchorClose, ...q05]
  const q95Full = [anchorClose, ...q95]
  const line = (values: number[]) => values.map((value, index) => `${index ? 'L' : 'M'}${x(index).toFixed(1)},${y(value).toFixed(1)}`).join(' ')
  const band = [...q95Full.map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`),
    ...q05Full.map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`).reverse()].join(' ')
  const actualMap = new Map((actualDates ?? []).map((day, index) => [day, actual?.[index] ?? 0]))
  const actualFull = [anchorClose, ...dates.map(day => actualMap.get(day)).filter((value): value is number => value != null)]
  const actualLine = actual?.length === dates.length ? line(actualFull) : ''
  const anchorX = x(0)
  const yTicks = Array.from({ length: 5 }, (_, index) => min + (max - min) * (4 - index) / 4)
  const labels = [anchorDate, dates[Math.floor((dates.length - 1) / 2)], dates.at(-1)].filter((value, index, values) => Boolean(value) && values.indexOf(value) === index)
  const labelIndexes = labels.map(label => label === anchorDate ? 0 : dates.indexOf(label!) + 1)

  return <svg className="kit-chart-svg" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="KiT 预测价格分位曲线">
    {yTicks.map(value => <g key={value}>
      <line x1={margin.left} x2={width - margin.right} y1={y(value)} y2={y(value)} className="kit-grid-line" />
      <text x={margin.left - 9} y={y(value) + 4} textAnchor="end" className="kit-axis-label">{value.toFixed(0)}</text>
    </g>)}
    <polygon points={band} className="kit-quantile-band" />
    {paths?.map((path, index) => <path key={index} d={line([anchorClose, ...path])} className="kit-raw-path" />)}
    <path d={line(q05Full)} className="kit-quantile-line" />
    <path d={line(q95Full)} className="kit-quantile-line" />
    <path d={line(medianFull)} className="kit-median-line" />
    {actualLine && <path d={actualLine} className="kit-actual-line" />}
    <line x1={anchorX} x2={anchorX} y1={margin.top} y2={height - margin.bottom} className="kit-anchor-line" />
    <text x={anchorX + 7} y={margin.top + 12} className="kit-anchor-label">ANCHOR</text>
    {labels.map((label, index) => <text key={`${label}-${index}`} x={x(labelIndexes[index])} y={height - 9}
      textAnchor={labelIndexes[index] === 0 ? 'start' : labelIndexes[index] === points - 1 ? 'end' : 'middle'} className="kit-axis-label">{label}</text>)}
  </svg>
}
