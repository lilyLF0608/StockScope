import type { HistoryResponse, Quote, SearchItem } from '../types/stock'
import type { Interval, MarketHistory, MarketQuote, MarketEvent } from '../types/market'

const configuredBase = import.meta.env.VITE_API_BASE_URL as string | undefined
const API_BASE = (configuredBase || 'http://127.0.0.1:8000/api/v1').replace(/\/$/, '')

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { Accept: 'application/json' },
      signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(15000)]) : AbortSignal.timeout(15000),
    })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new Error('行情服务连接失败或超时，请检查后端服务后重试。')
  }
  const body = await response.json().catch(() => ({})) as T & { error?: { message?: string } }
  if (!response.ok) throw new Error(body.error?.message ?? `请求失败（HTTP ${response.status}）`)
  return body
}

export async function searchStocks(query: string, signal?: AbortSignal): Promise<SearchItem[]> {
  const result = await request<{ items: SearchItem[] }>(`/stocks/search?q=${encodeURIComponent(query)}`, signal)
  return result.items
}

export function getQuote(symbol: string, signal?: AbortSignal): Promise<Quote> {
  return request<Quote>(`/stocks/${encodeURIComponent(symbol)}/quote`, signal)
}

export function getHistory(symbol: string, range: HistoryResponse['range'], signal?: AbortSignal): Promise<HistoryResponse> {
  return request<HistoryResponse>(`/stocks/${encodeURIComponent(symbol)}/history?range=${range}`, signal)
}

export function getMarketQuote(symbol: string, signal?: AbortSignal): Promise<MarketQuote> {
  return request<MarketQuote>(`/market/${encodeURIComponent(symbol)}/quote`, signal)
}

export function getWatchlistQuotes(symbols: string[], signal?: AbortSignal): Promise<MarketQuote[]> {
  const params = new URLSearchParams(symbols.map(symbol => ['symbols', symbol]))
  return request<MarketQuote[]>(`/market/watchlist/quotes?${params}`, signal)
}

export function getMarketHistory(symbol: string, interval: Interval, signal?: AbortSignal): Promise<MarketHistory> {
  const now = Date.now()
  const days = interval === '1d' ? 180 : 7
  const params = new URLSearchParams({
    interval, start: new Date(now - days * 86400000).toISOString(), end: new Date(now).toISOString(),
  })
  return request<MarketHistory>(`/market/${encodeURIComponent(symbol)}/bars?${params}`, signal)
}

export function getMarketEnvironment(signal?: AbortSignal) {
  return request<import('../components/MarketEnvironment').Environment>('/market/environment', signal)
}

export function getMarketEvents(symbol: string, interval: Interval, signal?: AbortSignal): Promise<{ symbol: string; interval: Interval; events: MarketEvent[]; status: string }> {
  return request(`/market/${encodeURIComponent(symbol)}/events?interval=${interval}`, signal)
}

export interface IntelItem {
  id: number
  stock_code: string
  source: string
  title: string
  raw_content: string
  clean_content: string
  url: string
  published_at: string
  fetched_at: string
  hot_score: number
}

export interface IntelListResponse { total: number; items: IntelItem[] }
export type FetchStatus = 'success' | 'partial' | 'partial_success' | 'failed' | 'skipped' | 'pending' | 'running'

export interface IntelSourceFetchResult {
  source: 'eastmoney_news' | 'cninfo_announcement' | 'tavily_search' | string
  status: FetchStatus
  started_at: string | null
  ended_at: string | null
  fetched: number
  inserted: number
  skipped: number
  retries: number
  error: string | null
}

export interface IntelFetchResponse {
  query: string
  fetched: number
  inserted: number
  skipped: number
  errors?: string[]
  run_id?: string
  trigger?: 'manual' | 'scheduled'
  status?: FetchStatus
  started_at?: string
  ended_at?: string
  source_results?: IntelSourceFetchResult[]
}
export interface IntelSchedulerStatus {
  enabled: boolean
  interval_seconds: number
  stock_codes: string[]
  last_run_at: string | null
  last_inserted: number
  last_error: string | null
  last_run_id?: string | null
  last_status?: FetchStatus | null
  last_source_results?: IntelSourceFetchResult[]
}

async function intelRequest<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}), ...init?.headers },
      signal: AbortSignal.timeout(20000),
    })
  } catch {
    throw new Error('场外资讯服务连接失败或超时，请检查后端服务后重试。')
  }
  const body = await response.json().catch(() => ({})) as T & { error?: { message?: string } }
  if (!response.ok) throw new Error(body.error?.message ?? `请求失败（HTTP ${response.status}）`)
  return body
}

export function fetchIntel(query: string): Promise<IntelFetchResponse> {
  return intelRequest<IntelFetchResponse>('/intel/fetch', { method: 'POST', body: JSON.stringify({ query }) })
}

export function getIntelFetchRun(runId: string): Promise<IntelFetchResponse> {
  return intelRequest<IntelFetchResponse>(`/intel/runs/${encodeURIComponent(runId)}`)
}

export function getIntel(query: string, limit = 50, source: 'all' | 'news' | 'announcement' | 'search' = 'all', sort: 'time' | 'hot' = 'time'): Promise<IntelListResponse> {
  const params = new URLSearchParams({ limit: String(limit), source, sort })
  if (query) params.set('query', query)
  const suffix = `?${params.toString()}`
  return intelRequest<IntelListResponse>(`/intel${suffix}`)
}

export function getIntelSchedulerStatus(): Promise<IntelSchedulerStatus> {
  return intelRequest<IntelSchedulerStatus>('/intel/scheduler')
}

