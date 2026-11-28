import type { ColorMode } from '../utils/market'

export function MarketColorToggle({ mode, onChange }: { mode: ColorMode; onChange: (mode: ColorMode) => void }) {
  return <button className="color-toggle" aria-label="切换涨跌配色" title="切换涨跌配色"
    onClick={() => onChange(mode === 'red-up' ? 'green-up' : 'red-up')}>
    <span className="color-dot" style={{ background: 'var(--up)' }} />
    <span>{mode === 'red-up' ? '红涨绿跌' : '绿涨红跌'}</span>
    <span aria-hidden="true">⇄</span>
  </button>
}
