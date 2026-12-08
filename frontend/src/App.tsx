import { useCallback, useEffect, useMemo, useState } from 'react'
import type { CSSProperties } from 'react'
import { Header, type AppPage } from './components/Header'
import { QuoteHero } from './components/QuoteHero'
import { ChartToolbar } from './components/ChartToolbar'
import type { ChartType } from './components/ChartToolbar'
import { StockChart } from './components/StockChart'
import { MetricsGrid } from './components/MetricsGrid'
import { Watchlist } from './components/Watchlist'
import { IntelFeed } from './components/IntelFeed'
import { useStockData } from './hooks/useStockData'
import { marketColors } from './utils/market'
import type { HistoryResponse } from './types/stock'

export default function App() {
  const [symbol, setSymbol] = useState(() => {
    try {
      const saved = window.localStorage.getItem('stockscope:selected-symbol')
      return saved && /^(\d{6}|SH\d{6}|SZ\d{6})$/.test(saved) ? saved : 'SZ399001'
    } catch { return 'SZ399001' }
  })
  const [page, setPage] = useState<AppPage>(() => {
    try { return window.localStorage.getItem('stockscope:active-page') === 'intel' ? 'intel' : 'market' }
    catch { return 'market' }
  })
  const [range, setRange] = useState<HistoryResponse['range']>('1D')
  const [type, setType] = useState<ChartType>('area')
  const colors = useMemo(() => marketColors('red-up'), [])
  const { data, loading, error, retry } = useStockData(symbol, range)
  const selectSymbol = useCallback((next: string) => setSymbol(next), [])

  useEffect(() => {
    try { window.localStorage.setItem('stockscope:selected-symbol', symbol) } catch { /* storage may be disabled */ }
  }, [symbol])

  useEffect(() => {
    try { window.localStorage.setItem('stockscope:active-page', page) } catch { /* storage may be disabled */ }
  }, [page])

  const marketPage = <>
    {loading ? <section className="hero-placeholder" aria-label="行情加载中" role="status" aria-busy="true"><span className="eyebrow">正在获取 {symbol} 的完整行情</span><div className="skeleton skeleton-title" /><div className="skeleton skeleton-price" /><div className="skeleton skeleton-subtitle" /></section> : error ? <section className="error-panel" role="alert"><span className="state-icon" aria-hidden="true">!</span><span className="eyebrow">行情暂不可用</span><h1>未能加载 {symbol}</h1><p>{error}</p><button className="primary-button" onClick={retry}>重试行情</button></section> : data ? <QuoteHero quote={data.quote} colors={colors} /> : <section className="error-panel"><p>暂无行情数据</p><button className="text-button" onClick={retry}>重新加载</button></section>}
    <Watchlist symbol={data?.quote.symbol} pending={loading ? symbol : undefined} quote={data?.quote} colors={colors} onSelect={selectSymbol} />
    <section className="chart-section" aria-label="历史行情"><ChartToolbar range={range} onRange={setRange} type={type} onType={setType} /><StockChart history={data?.history} type={type} colors={colors} loading={loading} change={data?.quote.change} onRetry={retry} /></section>
    {data ? <MetricsGrid quote={data.quote} /> : <section className="metrics-section metrics-loading" aria-busy={loading}><div className="section-heading"><h2>行情摘要</h2><span>{loading ? '正在同步模拟行情' : '暂无数据'}</span></div><div className="metrics-grid metrics-placeholder">{Array.from({ length: 8 }, (_, index) => <div key={index}><span className={loading ? 'skeleton skeleton-metric' : ''}>—</span></div>)}</div></section>}
    <div className="workspace-label"><span>市场 / 中国内地</span><span>本地模拟行情</span></div><aside className="data-disclaimer"><span className="disclaimer-mark" aria-hidden="true">i</span><p>所有报价、走势图及指标均为 <strong>Mock 模拟数据</strong>，不代表真实市场行情。仅用于产品功能演示，不构成投资建议。</p></aside>
  </>

  const intelPage = <section className="intel-page" aria-labelledby="intel-page-title"><div className="intel-page-hero"><span className="section-kicker">OFF-MARKET SIGNALS</span><h1 id="intel-page-title">个股资讯</h1><p>聚合多源场外信息，追踪当前选中股票的最新动态。</p></div><IntelFeed selectedSymbol={data?.quote.symbol ?? symbol} onSelect={selectSymbol} /></section>

  return <div className="app" style={{ '--up': colors.up, '--down': colors.down } as CSSProperties}><Header page={page} onPageChange={setPage} onSelect={selectSymbol} /><main className="main-content">{page === 'market' ? marketPage : intelPage}</main><footer className="site-footer"><span>StockScope <span className="footer-divider">/</span> 清晰洞察，始于数据。</span><span><a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView Lightweight Charts™</a><span className="footer-divider">·</span><a href="/licenses/NOTICE.txt" target="_blank" rel="noreferrer">版权与许可</a></span></footer></div>
}
