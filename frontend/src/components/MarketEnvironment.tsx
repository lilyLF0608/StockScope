export interface Environment {
  timestamp: string
  session: string
  status: 'available' | 'partial' | 'unavailable'
  indexes: Array<{
    symbol: string; name: string; latest_close: number | null; return_pct: number | null
    trade_date: string | null; change: number | null; source: string | null
    status: 'available' | 'partial' | 'unavailable'
  }>
  breadth: { status: string; coverage_ratio: number; valid_count: number; universe?: string; up_count: number; down_count: number; flat_count: number }
  sector_distribution: Array<{ name?: string; return_pct?: number | null }>
}

export function MarketEnvironment({ data, error }: { data?: Environment; error?: string }) {
  return <section className="market-environment" aria-label="市场环境">
    <div className="section-heading"><div><span className="section-kicker">MARKET ENVIRONMENT</span><h2>大盘与市场广度</h2></div></div>
    {error && <p role="alert">{error}</p>}
    {!data && !error && <p role="status">正在读取指数行情…</p>}
    {data && <>
      {data.status === 'partial' && <p role="status">指数数据为历史或不完整收盘数据，同日比较暂不完整。</p>}
      {data.status === 'unavailable' && <p role="status">指数数据暂不可用。</p>}
      <div className="environment-indexes">{(data.indexes ?? []).map(item => {
        const hasClose = data.status !== 'unavailable' && item.status !== 'unavailable' && Number.isFinite(item.latest_close)
        const verified = hasClose && item.status === 'available' && Boolean(item.trade_date)
        const signed = (value: number) => `${value >= 0 ? '+' : ''}${value.toFixed(2)}`
        return <article key={item.symbol} className="environment-index" data-status={item.status}>
          <span>{item.name}</span><strong>{hasClose ? item.latest_close?.toFixed(2) : '—'}</strong>
          <small>{hasClose ? (item.trade_date ?? '日期未知') : '收盘数据不可用'}</small>
          {hasClose && <small>{item.source === 'sina_index_daily' ? '新浪历史行情' : (item.source ?? '来源未知')} · {verified ? '已核验收盘' : '历史或不完整'}</small>}
          {verified && Number.isFinite(item.change) && Number.isFinite(item.return_pct) &&
            <small>{signed(item.change!)} 点 · {signed(item.return_pct!)}%</small>}
        </article>
      })}</div>
      <div className="environment-breadth" data-status={data.breadth.status}><strong>市场广度</strong>
        {data.breadth.status === 'unavailable' ? <span>暂无完整股票池，未生成全市场统计</span> : <span>上涨 {data.breadth.up_count} · 下跌 {data.breadth.down_count} · 平盘 {data.breadth.flat_count} · 覆盖 {(data.breadth.coverage_ratio * 100).toFixed(1)}%</span>}
      </div>
      <p className="environment-note">指数来源为新浪历史行情。行业分类、涨跌停规则和资金流向尚未纳入本区。</p>
    </>}
  </section>
}
