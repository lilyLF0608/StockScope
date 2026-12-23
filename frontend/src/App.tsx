import { useCallback, useEffect, useMemo, useState } from 'react'
import type { CSSProperties } from 'react'
import { Header, type AppPage } from './components/Header'
import { QuoteHero } from './components/QuoteHero'
import { ChartToolbar } from './components/ChartToolbar'
import type { IndicatorGroup } from './components/ChartToolbar'
import { StockChart } from './components/StockChart'
import { MetricsGrid } from './components/MetricsGrid'
import { Watchlist, watchlistStockSymbols } from './components/Watchlist'
import { IntelFeed } from './components/IntelFeed'
import { MarketEnvironment } from './components/MarketEnvironment'
import { useMarketOverview, useStockData } from './hooks/useStockData'
import { marketColors } from './utils/market'
import type { Interval } from './types/market'
import { IntegratedAnalysis } from './components/IntegratedAnalysis'

export default function App() {
  const [symbol, setSymbol] = useState(() => {
    try {
      const saved = window.localStorage.getItem('stockscope:selected-symbol')
      return saved && /^(\d{6}|SH\d{6}|SZ\d{6})$/.test(saved) ? saved : '600519'
    } catch { return '600519' }
  })
  const [page, setPage] = useState<AppPage>(() => {
    try { const saved = window.localStorage.getItem('stockscope:active-page'); return saved === 'intel' || saved === 'analysis' ? saved : 'market' }
    catch { return 'market' }
  })
  const [interval, setInterval] = useState<Interval>('1d')
  const [visible, setVisible] = useState<Record<IndicatorGroup, boolean>>({ MA: true, MACD: true, RSI: true, BOLL: true })
  const colors = useMemo(() => marketColors('red-up'), [])
  const { quote, history, supported, retry } = useStockData(symbol, interval, page === 'market')

  const { environment, watchlist } = useMarketOverview(page === 'market', watchlistStockSymbols)
  const selectedQuote = quote.data
  const watchlistQuotes = watchlist.data ?? []
  const displayedQuotes = selectedQuote
    ? [selectedQuote, ...watchlistQuotes.filter(item => item.symbol !== selectedQuote.symbol)]
    : watchlistQuotes

  const selectSymbol = useCallback((next: string) => setSymbol(next), [])

  useEffect(() => {
    try { window.localStorage.setItem('stockscope:selected-symbol', symbol) } catch { /* storage may be disabled */ }
  }, [symbol])

  useEffect(() => {
    try { window.localStorage.setItem('stockscope:active-page', page) } catch { /* storage may be disabled */ }
  }, [page])

  const marketPage = <>
    <MarketEnvironment data={environment.data} error={environment.error} />
    {!supported && <section className="error-panel" role="status"><h1>{symbol}</h1><p>该标的暂不支持真实行情，请搜索沪深 A 股代码。</p></section>}
    {supported && (quote.data ? <QuoteHero quote={quote.data} colors={colors} /> :
      <section className="hero-placeholder" role={quote.error ? 'alert' : 'status'}>
        <h1>{symbol}</h1><p>{quote.error ?? '正在加载报价…'}</p>
        {quote.error && <button className="text-button" onClick={retry}>重新加载</button>}
      </section>)}
    <Watchlist symbol={symbol} quotes={displayedQuotes}
      indexes={environment.data?.indexes ?? []} onSelect={selectSymbol} />
    {supported && <section className="chart-section" aria-label="股票行情图表">
      <ChartToolbar interval={interval} onInterval={setInterval} visible={visible}
        onToggle={group => setVisible(previous => ({ ...previous, [group]: !previous[group] }))} />
      {history.data?.coverage === 'partial' && <p role="status">行情覆盖不完整，图表仅展示本地可用数据。</p>}
      <StockChart history={history.data} visible={visible} colors={colors} loading={history.loading}
        error={history.error} onRetry={retry}
        />
    </section>}
    {quote.data && <MetricsGrid quote={quote.data} />}
  </>

  const analysisPage = <IntegratedAnalysis key={symbol} symbol={symbol} onSelect={selectSymbol} onOpenMarket={next => { selectSymbol(next); setPage('market') }} />

  const intelPage = <section className="intel-page" aria-labelledby="intel-page-title"><div className="intel-page-hero"><span className="section-kicker">OFF-MARKET SIGNALS</span><h1 id="intel-page-title">个股资讯</h1><p>聚合多源场外信息，追踪当前选中股票的最新动态。</p></div><IntelFeed selectedSymbol={symbol} onSelect={selectSymbol} /></section>

  return <div className="app" style={{ '--up': colors.up, '--down': colors.down } as CSSProperties}><Header page={page} onPageChange={setPage} onSelect={selectSymbol} /><main className="main-content">{page === 'market' ? marketPage : page === 'intel' ? intelPage : analysisPage}</main><footer className="site-footer"><span>StockScope <span className="footer-divider">/</span> 清晰洞察，始于数据。</span><span><a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView Lightweight Charts™</a><span className="footer-divider">·</span><a href="/licenses/NOTICE.txt" target="_blank" rel="noreferrer">版权与许可</a></span></footer></div>
}
