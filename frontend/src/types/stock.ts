export interface SearchItem {
  symbol: string
  name: string
  market: string
  exchange: string
}

export interface Quote extends SearchItem {
  price: number
  change: number
  change_pct: number
  open: number
  prev_close: number
  high: number
  low: number
  volume: number
  turnover: number
  pe: number
  market_cap: number
  is_mock: true
  data_source: 'mock'
  timestamp: string
}

export interface HistoryPoint {
  time: string
  open: number
  high: number
  low: number
  close: number
  volume: number
}

export interface HistoryResponse {
  symbol: string
  range: '1D' | '5D' | '1M' | '1Y'
  points: HistoryPoint[]
}

