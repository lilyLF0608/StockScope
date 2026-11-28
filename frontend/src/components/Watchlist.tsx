// Preset identities only. Quotes and chart points always come from FastAPI.
const presets = [
  ['SZ399001', '深证成指'], ['SH000001', '上证指数'], ['600519', '贵州茅台'],
  ['300750', '宁德时代'], ['601318', '中国平安'], ['000333', '美的集团'], ['000001', '平安银行'],
]

export function Watchlist({ symbol, pending, onSelect }: { symbol?: string; pending?: string; onSelect: (symbol: string) => void }) {
  return <section className="watchlist-section" aria-label="预设自选股"><div className="section-heading"><h2>市场关注</h2><span>预设自选 · A 股与指数</span></div>
    <div className="watchlist">{presets.map(([code, name]) => <button key={code} onClick={() => onSelect(code)}
      aria-pressed={symbol === code} aria-label={`切换${name}`} className={pending === code ? 'pending' : ''}>
      <span>{name}</span><small className="mono">{code}</small>
    </button>)}</div>
  </section>
}
