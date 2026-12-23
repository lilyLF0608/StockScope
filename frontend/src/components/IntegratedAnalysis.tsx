import { useEffect, useRef, useState } from 'react'
import { getAnalysisWatchlist, getFinalAnalysis, getLatestAnalysis, getMarketAnalysis, getMarketEnvironment } from '../services/api'
import type { AnalysisWatchItem, FinalAnalysisReport, MarketAnalysis } from '../types/stage4d'
import { IndexSummary, type Environment } from './MarketEnvironment'
import { KitPredictionAnalysis } from './KitPredictionAnalysis'

const labels = { bull: '多头分析师', bear: '空头分析师', chief: '综合决策分析师' } as const
const indicators = ['ma5', 'ma10', 'ma20', 'ma60', 'dif', 'dea', 'macd', 'rsi14', 'boll_upper', 'boll_mid', 'boll_lower']
const number = (value: number | null | undefined, digits = 2) => value == null ? '—' : value.toFixed(digits)
const percent = (value: number | null | undefined) => value == null ? '—' : `${number(value)}%`
const dateTime = (value?: string) => value ? new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', dateStyle: 'short', timeStyle: 'medium',
}).format(new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(value) ? value : value + '+08:00')) + ' 北京时间' : '—'

function normalizeStock(value: string) {
  const match = /^(?:(SH|SZ))?(\d{6})(?:\.(SH|SZ))?$/.exec(value.trim().toUpperCase())
  if (!match) return null
  const [, prefix, code, suffix] = match
  const exchange = /^(600|601|603|605|688|689)/.test(code) ? 'SH'
    : /^(000|001|002|003|300|301)/.test(code) ? 'SZ' : null
  return exchange && (!prefix || prefix === exchange) && (!suffix || suffix === exchange) ? `${code}.${exchange}` : null
}

export function IntegratedAnalysis({ symbol, onSelect, onOpenMarket }: {
  symbol: string
  onSelect: (symbol: string) => void
  onOpenMarket: (symbol: string) => void
}) {
  const selected = normalizeStock(symbol) ?? '300750.SZ'
  const code = selected.slice(0, 6)
  const [input, setInput] = useState(selected)
  const [watchlist, setWatchlist] = useState<AnalysisWatchItem[]>([])
  const [selectionError, setSelectionError] = useState('')
  const [market, setMarket] = useState<MarketAnalysis>()
  const [marketStatus, setMarketStatus] = useState('读取中')
  const [environment, setEnvironment] = useState<Environment>()
  const [indexError, setIndexError] = useState('')
  const [report, setReport] = useState<FinalAnalysisReport>()
  const [checkingCache, setCheckingCache] = useState(true)
  const [generation, setGeneration] = useState<string>()
  const [reportError, setReportError] = useState('')
  const cacheRequest = useRef<AbortController>(null)
  const activeRequest = useRef<AbortController>(null)

  useEffect(() => {
    const loader = new AbortController()
    cacheRequest.current = new AbortController()
    const cache = cacheRequest.current
    getAnalysisWatchlist().then(result => {
      if (!loader.signal.aborted) setWatchlist(result.items.filter(item => item.kind === 'stock'))
    }).catch(() => undefined)
    getMarketAnalysis(selected, loader.signal).then(result => {
      if (result.stock_code === selected) setMarket(result)
      setMarketStatus(result.data_quality?.status ?? result.status ?? 'unavailable')
    }).catch(() => { if (!loader.signal.aborted) setMarketStatus('unavailable') })
    getMarketEnvironment(loader.signal).then(setEnvironment)
      .catch(() => { if (!loader.signal.aborted) setIndexError('指数行情暂不可用。') })
    getLatestAnalysis(selected, cache.signal).then(result => {
      if (!cache.signal.aborted && result?.stock_code === selected) setReport(result)
    }).catch(() => { if (!cache.signal.aborted) setReportError('未能读取历史缓存，仍可生成新报告。') })
      .finally(() => { if (!cache.signal.aborted) setCheckingCache(false) })
    return () => {
      loader.abort()
      cache.abort()
      activeRequest.current?.abort()
    }
  }, [selected])

  function chooseStock(value: string) {
    const ticker = normalizeStock(value)
    if (!ticker) {
      setSelectionError('请输入有效的沪深 A 股代码，例如 300750.SZ。')
      return
    }
    setSelectionError('')
    setInput(ticker)
    onSelect(ticker.slice(0, 6))
  }

  async function generate() {
    if (activeRequest.current) return
    cacheRequest.current?.abort()
    setCheckingCache(false)
    const controller = new AbortController()
    activeRequest.current = controller
    const asOf = new Date().toISOString()
    setGeneration(asOf)
    setReport(undefined)
    setReportError('')
    try {
      const result = await getFinalAnalysis(selected, asOf, false, controller.signal)
      if (controller.signal.aborted) return
      if (result.stock_code !== selected) throw new Error('报告股票代码与当前选择不一致。')
      setReport(result)
    } catch (error) {
      if (!controller.signal.aborted) setReportError(error instanceof Error ? error.message : '报告生成失败。')
    } finally {
      activeRequest.current = null
      if (!controller.signal.aborted) setGeneration(undefined)
    }
  }

  const selectedName = watchlist.find(item => item.symbol === code)?.name ?? report?.company_name
  const summary = report?.input_snapshot.market_analysis ?? market
  const data = summary?.market_data
  const text = report?.input_snapshot.text_summary
  const chief = report?.roles.chief
  const snapshotIndexes = report?.input_snapshot.market_environment
  const hasSnapshotIndexes = Boolean(snapshotIndexes?.indexes.length)
  const indexes = hasSnapshotIndexes ? snapshotIndexes?.indexes : environment?.indexes
  const indexStatus = hasSnapshotIndexes ? snapshotIndexes?.status : environment?.status

  return <section className="analysis-page" aria-labelledby="analysis-title">
    <div className="analysis-hero">
      <div><span className="section-kicker">INTEGRATED EVIDENCE</span><h1 id="analysis-title">场内外综合研判</h1><p>结合个股文本、盘面指标和多角色观点。</p></div>
      <form className="analysis-search" onSubmit={event => { event.preventDefault(); chooseStock(input) }}>
        <select aria-label="选择自选股" value={code} onChange={event => chooseStock(event.target.value)}>
          {!watchlist.some(item => item.symbol === code) && <option value={code}>{selected}</option>}
          {watchlist.map(item => <option key={item.symbol} value={item.symbol}>{item.name} · {item.symbol}.{item.exchange === 'SSE' ? 'SH' : 'SZ'}</option>)}
        </select>
        <input aria-label="股票代码" value={input} onChange={event => setInput(event.target.value)} placeholder="例如 600519.SH" />
        <button type="submit" className="secondary-button">切换</button>
        <button type="button" className="primary-button" disabled={Boolean(generation)} onClick={generate}>{generation ? '分析中…' : '生成综合研判'}</button>
      </form>
    </div>
    {selectionError && <p role="alert">{selectionError}</p>}
    <div className="analysis-meta">
      <div><span>股票</span><strong>{selectedName ? `${selectedName} · ` : ''}{selected}</strong></div>
      <div><span>分析时点</span><strong>{dateTime(report?.as_of ?? generation)}</strong></div>
      <div><span>报告生成时间</span><strong>{dateTime(report?.generated_at)}</strong></div>
    </div>
    <section className="analysis-card chief-summary-card" aria-label="综合研判结论">
      <div className="section-heading"><h2>综合研判结论</h2>{report && <span className="role-outlook">{report.cached ? '历史缓存' : '本次生成'} · {report.status === 'complete' ? '完整' : '部分可用'}</span>}</div>
      {chief?.content ? <><strong>{chief.content.outlook}</strong><p className="chief-summary-text">{(chief.content.comparison?.[0] ?? chief.content.claims[0])?.text}</p>
        <p className="chief-summary-evidence">主要依据 {(chief.content.comparison?.[0] ?? chief.content.claims[0])?.refs.join('、')}</p></>
        : <p role="status">{generation ? '正在生成多角色分析…' : checkingCache ? '正在读取当前股票的历史缓存…'
          : report ? '综合决策分析师暂不可用。' : '暂无当前股票的报告。选择股票后，点击「生成综合研判」。'}</p>}
      {reportError && <p role="alert">{reportError}</p>}
    </section>
    <div className="analysis-grid">
      <section className="analysis-card"><div className="section-heading"><h2>文本情报量化</h2></div>
        {text ? <><p>文本 {text.text_count} 条 · 情绪 {number(text.sentiment_mean, 4)} · 利好 {percent(text.bullish_share == null ? null : text.bullish_share * 100)} · 利空 {percent(text.bearish_share == null ? null : text.bearish_share * 100)}</p>
          <p className="muted">{text.status} · 来源 {Array.from(new Set(report.input_snapshot.text_items.map(item => item.source))).join('、') || '—'}</p>
          <div className="analysis-events">{Object.entries(text.event_counts ?? {}).map(([name, count]) => <span key={name}>{name} <b>{count}</b></span>)}</div></>
          : <p className="muted">报告生成后展示文本量化和事件统计。</p>}
      </section>
      <section className="analysis-card"><div className="section-heading"><h2>盘面技术指标</h2></div>
        <div className="indicator-list">{indicators.map(name => <span key={name}>{name.toUpperCase()} <b>{number(summary?.technical_indicators?.[name], 3)}</b></span>)}</div>
        <p className="muted">交易日 {data?.latest_datetime?.slice(0, 10) ?? '—'} · {data?.source ?? '来源未知'}</p>
      </section>
    </div>
    <div className="analysis-signal-bar"><span>文本 {report?.signals.text_sentiment.direction ?? '—'}</span><span>技术 {report?.signals.technical.direction ?? '—'}</span><span>一致性 {report?.signals.consistency ?? '—'}</span><span>KiT {report?.signals.kit.status ?? market?.kit_prediction?.status ?? '—'}</span></div>

    <section className="analysis-card fusion-summary" aria-label="方案 C 融合摘要">
      <div className="section-heading"><h2>方案 C 融合摘要</h2><span>{report?.signals.decision_fusion?.data_quality ?? '等待报告'}</span></div>
      {report?.signals.decision_fusion ? <>
        <div className="analysis-events">
          <span>方向 <b>{report.signals.decision_fusion.direction}</b></span>
          <span>融合分数 <b>{number(report.signals.decision_fusion.score, 4)}</b></span>
          <span>冲突状态 <b>{report.signals.decision_fusion.conflict}</b></span>
          <span>Control Signal <b>{report.signals.control_signal?.direction ?? 'unavailable'}</b></span>
        </div>
        <p className="muted">固定权重 文本 {report.signals.decision_fusion.weights.text ?? '?'} ? 技术 {report.signals.decision_fusion.weights.technical ?? '?'} ? KiT {report.signals.decision_fusion.weights.kit ?? '?'}?缺失信号按可用权重重新归一化。</p>
        <p className="muted">KiT 20日中位收益 {percent(report.signals.control_signal?.median_return_20 == null ? null : report.signals.control_signal.median_return_20 * 100)} ? Q05/Q95 {percent(report.signals.control_signal?.q05_return_20 == null ? null : report.signals.control_signal.q05_return_20 * 100)} / {percent(report.signals.control_signal?.q95_return_20 == null ? null : report.signals.control_signal.q95_return_20 * 100)} ? 路径上涨占比 {percent(report.signals.control_signal?.path_up_fraction == null ? null : report.signals.control_signal.path_up_fraction * 100)}?未校准路径统计?</p>
        {report.signals.control_signal?.usage_type === 'historical_replay' && <p className="muted">历史回放，非实时预测。KiT 仅作为方案 C 的一个输入信号。</p>}
      </> : <p className="muted">生成报告后显示决策级后融合和 Control Signal。KiT 缺失时保留 unavailable，不生成替代值。</p>}
    </section>    <div className="analysis-grid roles-grid">{Object.entries(labels).map(([role, label]) => {
      const item = report?.roles[role as keyof typeof labels]
      return <section className="analysis-card role-card" key={role}><div className="section-heading"><h2>{label}</h2><span>{item?.content?.outlook ?? item?.status}</span></div>
        {item?.content ? Object.entries({ 观点: item.content.claims, 风险: item.content.risks, 双方比较: item.content.comparison }).map(([heading, claims]) => claims?.length ? <div key={heading}><h3>{heading}</h3>{claims.map((claim, index) => <p className="role-point" key={index}>{claim.text} <em>{claim.refs.join('、')}</em></p>)}</div> : null)
          : <p className="muted">{item?.reason ?? '等待报告'}</p>}
      </section>
    })}</div>
    <KitPredictionAnalysis activeStockCode={selected} />
    <section className="analysis-card stock-summary">
      <div className="section-heading"><h2>个股盘面摘要</h2><button type="button" className="text-button" onClick={() => onOpenMarket(code)}>查看完整行情</button></div>
      <p>收盘价 <strong>{number(data?.latest_close)}</strong> · 单日涨跌幅 <strong>{percent(data?.recent_returns_pct?.['1'])}</strong></p>
      <p className="muted">交易日 {data?.latest_datetime?.slice(0, 10) ?? '—'} · 来源 {data?.source ?? '—'} · {data?.adjustment ?? '复权未知'} · {summary?.data_quality?.status ?? summary?.status ?? marketStatus}</p>
    </section>
    <section className="analysis-card index-panel">
      <div className="section-heading"><h2>大盘环境摘要</h2><span>{indexStatus ?? '—'}</span></div>
      {report && !hasSnapshotIndexes && <p className="muted">该报告没有指数快照。以下为独立行情，未进入这份报告。</p>}
      {indexes?.length ? <IndexSummary indexes={indexes} /> : <p className="muted">{indexError || '正在读取指数行情…'}</p>}
      {report?.signals.market_environment && <p className="muted">报告大盘参考方向 {report.signals.market_environment.direction}</p>}
    </section>
    <section className="analysis-card report-export">
      <div className="section-heading"><h2>完整综合报告及证据索引</h2></div>
      {report ? <><p className="muted">输入快照 <code>{report.input_snapshot_hash}</code></p>
        <div className="analysis-actions">
          <button className="text-button" onClick={() => download(report.stock_code + '-analysis.json', JSON.stringify(report, null, 2), 'application/json')}>下载 JSON</button>
          {report.markdown && <button className="text-button" onClick={() => download(report.stock_code + '-analysis.md', report.markdown!, 'text/markdown')}>下载 Markdown</button>}
        </div>
        <details><summary>查看文本证据（{report.input_snapshot.text_items.length} 条）</summary>
          <ul>{report.input_snapshot.text_items.map(item => <li key={item.evidence_id}>{item.evidence_id} · {item.title} · {item.source} · 发布 {item.published_at} · 抓取 {item.fetched_at}</li>)}</ul>
        </details>
        <p className="muted">M 系列引用个股盘面与技术指标，I 系列引用指数快照，S1 引用文本汇总。完整映射见 JSON。</p></> : <p className="muted">当前没有可导出的报告。</p>}
    </section>
  </section>
}

function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
