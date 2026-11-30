import { StockSearch } from './StockSearch'
import { MarketColorToggle } from './MarketColorToggle'
import type { ColorMode } from '../utils/market'

export function Header({ mode, onModeChange, onSelect }: {
  mode: ColorMode; onModeChange: (mode: ColorMode) => void; onSelect: (symbol: string) => void
}) {
  return <header className="site-header"><div className="header-inner">
    <a className="brand" href="#" aria-label="StockScope 首页"><span className="brand-icon"><svg width="23" height="23" viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M3 18V7M9 17V11M15 14V4M21 11V7" stroke="currentColor" strokeWidth="2" /><path d="m3 13 6 2 6-7 6 1" stroke="currentColor" strokeWidth="1.5" /></svg></span>StockScope<span className="brand-market">CN / A股</span></a>
    <StockSearch onSelect={onSelect} />
    <MarketColorToggle mode={mode} onChange={onModeChange} />
  </div></header>
}
