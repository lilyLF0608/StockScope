import { useEffect, useState } from 'react'
import { fetchIntel, getIntel, getIntelFetchRun, getIntelSchedulerStatus } from '../services/api'
import type { IntelFetchResponse, IntelItem, IntelSchedulerStatus, IntelSourceFetchResult } from '../services/api'
import { articleTimeDisplay, fetchStatusLabel, friendlyFetchError, normalizeFetchStatus, sourceStatusLabel } from '../utils/intelStatus'
import { displayTime } from '../utils/format'

interface IntelFeedProps { selectedSymbol?: string; onSelect?: (symbol: string) => void }

const sourceDefinitions = [
  { id: 'eastmoney_news', label: '东方财富' },
  { id: 'cninfo_announcement', label: '巨潮资讯' },
  { id: 'tavily_search', label: 'Tavily' },
] as const

const runStorageKey = (stockCode: string) => `stockscope:last-intel-run:${stockCode}`

export function IntelFeed({ selectedSymbol, onSelect }: IntelFeedProps) {
  const initialCode = selectedSymbol && /^\d{6}$/.test(selectedSymbol) ? selectedSymbol : '600519'
  const [query, setQuery] = useState(initialCode)
  const [items, setItems] = useState<IntelItem[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<IntelFetchResponse | null>(null)
  const [restoringRun, setRestoringRun] = useState(true)
  const [showRaw, setShowRaw] = useState(false)
  const [sourceFilter, setSourceFilter] = useState<'all' | 'news' | 'announcement' | 'search'>('all')
  const [sort, setSort] = useState<'time' | 'hot'>('time')
  const [scheduler, setScheduler] = useState<IntelSchedulerStatus | null>(null)

  useEffect(() => {
    setQuery(initialCode)
    setResult(null)
    setRestoringRun(true)
    let runId: string | null = null
    try { runId = window.localStorage.getItem(runStorageKey(initialCode)) } catch { /* storage may be disabled */ }
    if (!runId) {
      setRestoringRun(false)
      return
    }
    let active = true
    void getIntelFetchRun(runId).then(previousRun => {
      if (active && previousRun.query === initialCode) setResult(previousRun)
    }).catch(() => {
      if (active) {
        try { window.localStorage.removeItem(runStorageKey(initialCode)) } catch { /* storage may be disabled */ }
      }
    }).finally(() => { if (active) setRestoringRun(false) })
    return () => { active = false }
  }, [initialCode])

  useEffect(() => {
    void getIntel(initialCode, 50, sourceFilter, sort).then(response => {
      setItems(response.items)
      setTotal(response.total)
    }).catch(() => undefined)
  }, [initialCode, sourceFilter, sort])

  useEffect(() => {
    let active = true
    const refreshStatus = () => { void getIntelSchedulerStatus().then(status => { if (active) setScheduler(status) }).catch(() => undefined) }
    refreshStatus()
    const timer = window.setInterval(refreshStatus, 60000)
    return () => { active = false; window.clearInterval(timer) }
  }, [])

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const code = query.trim().toUpperCase()
    if (!/^(\d{6}|SH\d{6}|SZ\d{6}|BJ\d{6}|\d{6}\.(SH|SZ|BJ))$/.test(code)) {
      setError('请输入六位 A 股代码或境内指数代码，例如 600519、SZ399001。')
      return
    }
    setLoading(true)
    setError('')
    try {
      const fetched = await fetchIntel(code)
      onSelect?.(fetched.query)
      if (fetched.run_id) {
        try { window.localStorage.setItem(runStorageKey(fetched.query), fetched.run_id) } catch { /* storage may be disabled */ }
      }
      let currentRun = fetched
      if (fetched.run_id) {
        try { currentRun = await getIntelFetchRun(fetched.run_id) } catch { /* retain the POST result if batch lookup is temporarily unavailable */ }
      }
      setResult(currentRun)
      setQuery(fetched.query)
      const response = await getIntel(fetched.query, 50, sourceFilter, sort)
      setItems(response.items)
      setTotal(response.total)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '抓取资讯失败，请重试。')
    } finally {
      setLoading(false)
    }
  }

  const sourceResult = (source: string): IntelSourceFetchResult | undefined => result?.source_results?.find(item => item.source === source)
  const runErrors = result?.source_results?.filter(item => item.error).map(item => ({ source: item.source, error: item.error! }))
    ?? (result?.errors ?? []).map(message => ({ source: '抓取任务', error: message }))
  const hasFetchErrors = runErrors.length > 0

  return <section className="intel-section" aria-labelledby="intel-heading">
    <div className="intel-heading-row">
      <div><span className="section-kicker">OFF-MARKET SIGNALS</span><h2 id="intel-heading">资讯动态</h2></div>
      <span className="intel-count">已入库 {total} 条</span>
    </div>
    <form className="intel-query" onSubmit={submit}>
      <label htmlFor="intel-stock-code">股票代码</label>
      <input id="intel-stock-code" inputMode="numeric" maxLength={10} value={query} onChange={event => setQuery(event.target.value)} placeholder="输入代码，如 600519" />
      <button type="submit" disabled={loading}>{loading ? '正在抓取…' : '抓取资讯'}</button>
    </form>
    <section className="intel-fetch-status" aria-label="最近一次抓取状态" aria-live="polite">
      {result ? <>
        <div className="intel-fetch-summary">
          <span>最近一次抓取 · {result.query} · {displayTime(result.started_at || result.ended_at || '')}</span>
          <span className={`intel-status-badge status-${normalizeFetchStatus(result.status)}`}>{fetchStatusLabel(result.status)}</span>
        </div>
        <div className="intel-fetch-counts">
          <span><strong>{result.fetched}</strong>本次获取</span>
          <span><strong>{result.inserted}</strong>新增入库</span>
          <span><strong>{result.skipped}</strong>重复跳过</span>
        </div>
        <div className="intel-source-statuses">
          {sourceDefinitions.map(source => {
            const status = sourceResult(source.id)
            return <div className="intel-source-status" key={source.id}>
              <span className="intel-source-name">{source.label}</span>
              <span className={`intel-status-badge status-${normalizeFetchStatus(status?.status)}`}>{sourceStatusLabel(status)}</span>
              <span className="intel-source-counts">获取 {status?.fetched ?? '—'} · 新增 {status?.inserted ?? '—'} · 重复 {status?.skipped ?? '—'}</span>
              {status?.error && <span className="intel-source-friendly-error">{friendlyFetchError(status.error)}</span>}
            </div>
          })}
        </div>
        {result.run_id && <details className="intel-error-details">
          <summary>{hasFetchErrors ? '查看错误详情' : '查看批次详情'}</summary>
          <p>run_id：<code>{result.run_id}</code></p>
          {hasFetchErrors ? runErrors.map((entry, index) => <pre key={`${entry.source}-${index}`}>{entry.source}：{entry.error}</pre>) : <p>本次未记录来源错误。</p>}
        </details>}
      </> : <p className="intel-no-fetch">{restoringRun ? '正在恢复最近一次抓取批次…' : '尚无本次抓取记录；历史资讯数量仅表示已入库总量。'}</p>}
      {loading && <p className="intel-fetching-note" role="status">正在请求各资讯来源，完成后显示本次抓取统计…</p>}
      {error && <p className="intel-error" role="alert">{friendlyFetchError(error)} <details className="intel-inline-error"><summary>查看错误详情</summary><pre>{error}</pre></details></p>}
    </section>
    <div className="intel-controls">
      <span className="intel-source-legend"><span>东方财富（财经新闻）</span><span>巨潮资讯（公司公告）</span><span>Tavily（网页搜索）</span></span>
      <button type="button" className="intel-toggle" aria-pressed={showRaw} onClick={() => setShowRaw(value => !value)}>
        {showRaw ? '当前：原始文本' : '当前：清洗后文本'}
      </button>
    </div>
    <div className="intel-filters" role="group" aria-label="资讯来源筛选">
      {([['all', '全部'], ['news', '新闻'], ['announcement', '公告'], ['search', '网页热点']] as const).map(([value, label]) => <button type="button" key={value} aria-pressed={sourceFilter === value} onClick={() => setSourceFilter(value)}>{label}</button>)}
      <span className="intel-filter-divider" />
      {([['time', '按时间'], ['hot', '按热度']] as const).map(([value, label]) => <button type="button" key={value} aria-pressed={sort === value} onClick={() => setSort(value)}>{label}</button>)}
    </div>
    {scheduler && <p className="intel-scheduler-state">{scheduler.enabled
      ? `定时更新：每 ${Math.round(scheduler.interval_seconds / 60)} 分钟 · ${scheduler.last_run_at ? `上次 ${new Date(scheduler.last_run_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', hour12: false })} 新增 ${scheduler.last_inserted} 条` : '等待首次轮询'}`
      : '定时更新未启用 · 可在 backend/.env 设置 INTEL_SCHEDULER_ENABLED=true'}</p>}
    {scheduler?.last_error && <p className="intel-warning">定时更新异常：{scheduler.last_error}</p>}
    {items.length ? <div className="intel-list">
      {items.map(item => {
        const articleTime = articleTimeDisplay(item)
        return <article className="intel-card" key={item.id}>
        <div className="intel-card-meta"><span className={`intel-source ${item.source === 'cninfo_announcement' ? 'intel-announcement-source' : item.source === 'tavily_search' ? 'intel-search-source' : ''}`}>{item.source === 'cninfo_announcement' ? '巨潮公告' : item.source === 'tavily_search' ? '搜索热点' : '东方财富新闻'}</span><span className="intel-article-time">{articleTime.label}：{articleTime.value}{articleTime.fetchedAt && <small>{articleTime.fetchedAt}</small>}</span><span>{item.stock_code}</span>{sort === 'hot' && <span className="intel-hot-score">热度 {item.hot_score.toFixed(2)}</span>}</div>
        <h3><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a></h3>
        <p className="intel-content">{showRaw ? item.raw_content : item.clean_content}</p>
      </article>
      })}
    </div> : <div className="intel-empty">{loading ? '正在同步资讯…' : '暂无已入库资讯。输入股票代码并抓取后，资讯会显示在这里。'}</div>}
  </section>
}
