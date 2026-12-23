export type Interval = '1d' | '5m'
export type Indicator = 'ma5' | 'ma10' | 'ma20' | 'ma60' | 'dif' | 'dea' | 'macd' | 'rsi6' | 'rsi12' | 'rsi14' | 'rsi24' | 'boll_mid' | 'boll_upper' | 'boll_lower'

export interface MarketBar {
  symbol: string
  timestamp: string
  end_at: string
  as_of: string | null
  fetched_at: string
  source: string
  open: number
  high: number
  low: number
  close: number
  volume: number
  amount: number
  is_complete: boolean
  indicators: Partial<Record<Indicator, number | null>>
}

export interface MarketHistory {
  symbol: string
  interval: Interval
  coverage: 'available' | 'partial' | 'empty'
  items: MarketBar[]
  source?: string
  last_updated?: string
  latest_datetime?: string | null
  reason?: string
  missing_sessions?: string[]
}

export interface MarketQuote {
  symbol: string
  exchange: string
  name: string | null
  latest_price: number | null
  prev_close: number | null
  trade_date: string | null
  change: number | null
  return_pct: number | null
  price_status: PriceStatus
  open: number | null
  high: number | null
  low: number | null
  volume: number | null
  amount: number | null
  source: string | null
  timestamp: string | null
  as_of: string | null
  fetched_at: string | null
  status: 'current' | 'recent' | 'stale' | 'unavailable'
  session: 'trading' | 'closed' | 'off_hours' | 'unknown'
  suspension: 'unknown'
}

export type PriceStatus = 'live' | 'recent_close' | 'historical' | 'unavailable'

export interface MarketEvent {
  event_type: 'volume_up' | 'volume_down' | 'volume_shrink_up' | 'volume_shrink_down' | 'limit_up' | 'limit_down'
  symbol: string
  exchange: string
  event_time: string
  timestamp: string
  evidence: Record<string, string | number | null>
  threshold_version: string
  source: string
  status: 'available' | 'partial' | 'unknown'
}

export function supportsMarket(symbol: string): boolean {
  return /^(?:(?:SH)?(?:600|601|603|605|688|689)|(?:SZ)?(?:000|001|002|003|300|301))\d{3}$/.test(symbol)
}
