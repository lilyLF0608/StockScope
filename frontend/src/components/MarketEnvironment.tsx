export interface IndexClose {
  symbol: string
  name: string
  latest_close: number | null
  return_pct: number | null
  historical_return_pct?: number | null
  trade_date: string | null
  change?: number | null
  source: string | null
  status: string
}

interface Breadth {
  status: string
  reason?: string
  trade_date?: string | null
  requested_trade_date?: string
  fallback_used?: boolean
  source?: string
  universe_count?: number | null
  latest_list_count?: number | null
  latest_list_date?: string | null
  valid_count?: number | null
  excluded_count?: number | null
  missing_count?: number | null
  coverage_ratio?: number | null
  up_count?: number | null
  down_count?: number | null
  flat_count?: number | null
  limit_up_count?: number | null
  limit_down_count?: number | null
  up_ratio?: number | null
  up_down_ratio?: number | null
  data_version?: string
  basic_breadth?: { status?: string; source?: string }
  limit_breadth?: { status?: string; reason?: string }
}

export interface Environment {
  timestamp: string
  session: string
  status: 'available' | 'partial' | 'unavailable'
  indexes: IndexClose[]
  breadth: Breadth
  sector_distribution: Array<{ name?: string; return_pct?: number | null }>
}

export function IndexSummary({ indexes }: { indexes: IndexClose[] }) {
  const signed = (value: number) => `${value >= 0 ? '+' : ''}${value.toFixed(2)}`
  return <div className="environment-indexes">{indexes.map(item => {
    const hasClose = item.status !== 'unavailable' && item.latest_close != null
    return <article key={item.symbol} className="environment-index" data-status={item.status}>
      <span>{item.name}</span><strong>{hasClose ? item.latest_close?.toFixed(2) : '—'}</strong>
      <small>{item.trade_date ?? '交易日未知'} · {item.status}</small>
      <small>{item.source === 'sina_index_daily' ? '新浪历史行情' : (item.source ?? '来源未知')}</small>
      <small>{item.change != null && `${signed(item.change)} 点 · `}{item.return_pct != null ? `${signed(item.return_pct)}%`
        : item.historical_return_pct != null ? `历史涨跌幅 ${signed(item.historical_return_pct)}%` : '涨跌幅 —'}</small>
    </article>
  })}</div>
}

const reasons: Record<string, string> = {
  stock_master_empty: '本地证券名单为空。',
  universe_version_unavailable: '缺少与目标交易日对应的完整证券名单。',
  incomplete_full_universe_bars: '目标交易日的全市场收盘日线覆盖不足。',
  daily_reference_unavailable: '缺少当日有效昨收或涨跌停价格，无法核验广度。',
  trading_calendar_unavailable: '无法核验最近完整交易日。',
  session_not_completed: '指定日期不是已完成的交易日。',
  verified_snapshot_unavailable: '该交易日尚无已验收市场广度快照。',
}

export function MarketEnvironment({ data, error }: { data?: Environment; error?: string }) {
  return <section className="market-environment" aria-label="市场环境">
    <div className="section-heading"><div><span className="section-kicker">MARKET ENVIRONMENT</span><h2>大盘与市场广度</h2></div></div>
    {error && <p role="alert">{error}</p>}
    {!data && !error && <p role="status">正在读取市场环境…</p>}
    {data && <><IndexSummary indexes={data.indexes} /><BreadthSummary data={data.breadth} /></>}
  </section>
}

function BreadthSummary({ data }: { data: Breadth }) {
  const count = (value?: number | null) => value == null ? '—' : value.toLocaleString('zh-CN')
  const percent = (value?: number | null) => value == null ? '—' : `${(value * 100).toFixed(2)}%`
  const basicAvailable = (data.basic_breadth?.status ?? data.status) === 'available'
  const limitPending = data.limit_breadth?.status !== 'available' || data.limit_up_count == null || data.limit_down_count == null
  const metrics = [
    ['上涨', basicAvailable ? count(data.up_count) : '—'],
    ['下跌', basicAvailable ? count(data.down_count) : '—'],
    ['平盘', basicAvailable ? count(data.flat_count) : '—'],
    ['涨停', limitPending ? '待核验' : count(data.limit_up_count)],
    ['跌停', limitPending ? '待核验' : count(data.limit_down_count)],
    ['上涨比例', basicAvailable ? percent(data.up_ratio) : '—'],
    ['涨跌比', basicAvailable ? (data.up_down_ratio?.toFixed(5) ?? '—') : '—'],
  ]
  return <div className="environment-breadth" data-status={data.status}>
    <div><strong>全市场广度</strong> <span>{data.trade_date ?? '交易日未知'} · {basicAvailable ? '基础广度已验收' : '基础广度不可用'}</span></div>
    {data.fallback_used && <p>请求日期 {data.requested_trade_date} 暂无快照，当前展示最近已验收统计日期 {data.trade_date}。</p>}
    {data.reason && <p>{reasons[data.reason] ?? data.reason}</p>}
    <dl className="breadth-grid">{metrics.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
    <p>当日名单 {count(data.universe_count)} · 有效日线 {count(data.valid_count)} · 排除 {count(data.excluded_count)} · 缺失 {count(data.missing_count)} · 覆盖率 {percent(data.coverage_ratio)}</p>
    {data.latest_list_date && <p>最新已采集名单 {data.latest_list_date} · {count(data.latest_list_count)} 只</p>}
    {data.source && <p>数据来源 {data.source} · {basicAvailable ? '基础统计已通过逐证券核验' : '待验收'}</p>}
    {limitPending && <p>涨停、跌停统计待交易所逐证券价限核验，当前不计入数字。</p>}
  </div>
}
