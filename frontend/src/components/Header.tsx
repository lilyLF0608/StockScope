import { StockSearch } from './StockSearch'

export type AppPage = 'market' | 'intel' | 'analysis'

export function Header({ page, onPageChange, onSelect }: { page: AppPage; onPageChange: (page: AppPage) => void; onSelect: (symbol: string) => void }) {
  return <header className="site-header"><div className="header-inner">
    <button className="brand" type="button" onClick={() => onPageChange('market')} aria-label="StockScope 首页"><span className="brand-icon"><svg width="23" height="23" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M3 18V7M9 17V11M15 14V4M21 11V7" stroke="currentColor" strokeWidth="2" /><path d="m3 13 6 2 6-7 6 1" stroke="currentColor" strokeWidth="1.5" /></svg></span>StockScope<span className="brand-market">CN / A股</span></button>
    <nav className="primary-nav" aria-label="主导航"><button type="button" className={page === 'market' ? 'nav-link is-active' : 'nav-link'} onClick={() => onPageChange('market')}>行情</button><button type="button" className={page === 'intel' ? 'nav-link is-active' : 'nav-link'} onClick={() => onPageChange('intel')}>个股资讯</button><button type="button" className={page === 'analysis' ? 'nav-link is-active' : 'nav-link'} onClick={() => onPageChange('analysis')}>场内外综合研判</button></nav>
    <StockSearch onSelect={onSelect} />
  </div></header>
}
