import type { HistoryResponse, Quote, SearchItem } from '../types/stock'
import type { Interval, MarketHistory, MarketQuote, MarketEvent } from '../types/market'
import type { FinalAnalysisReport, KitPredictionRecord, KitPredictionUsage } from '../types/stage4d'

const marketCode = (symbol: string) => symbol.trim().toUpperCase().replace(/\.(SH|SZ)$/, '').replace(/^(SH|SZ)(?=\d)/, '')

const configuredBase = import.meta.env.VITE_API_BASE_URL as string | undefined
const API_BASE = (configuredBase || 'http://127.0.0.1:8010/api/v1').replace(/\/$/, '')

async function request<T>(path: string, signal?: AbortSignal, timeoutMs = 15000): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { Accept: 'application/json' },
      signal: signal ? AbortSignal.any([signal, AbortSignal.timeout(timeoutMs)]) : AbortSignal.timeout(timeoutMs),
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
  return request<MarketQuote>(`/market/${encodeURIComponent(marketCode(symbol))}/quote`, signal)
}

export function getWatchlistQuotes(symbols: string[], signal?: AbortSignal): Promise<MarketQuote[]> {
  const params = new URLSearchParams(symbols.map(symbol => ['symbols', symbol]))
  return request<MarketQuote[]>(`/market/watchlist/quotes?${params}`, signal)
}

export function getMarketHistory(symbol: string, interval: Interval, signal?: AbortSignal): Promise<MarketHistory> {
  const now = Date.now()
  // Daily charts need enough real history for MA60 and longer trend context.
  // The backend caps requests at ten years and still returns only source rows.
  const days = interval === '1d' ? 1095 : 7
  const params = new URLSearchParams({
    interval, start: new Date(now - days * 86400000).toISOString(), end: new Date(now).toISOString(),
  })
  return request<MarketHistory>(`/market/${encodeURIComponent(marketCode(symbol))}/bars?${params}`, signal, 60000)
}

export interface AnalysisWatchItem { symbol: string; exchange: string; name: string; kind: 'stock' | 'index'; code?: string }
export function getAnalysisWatchlist(): Promise<{ items: AnalysisWatchItem[]; source: string; status: string }> {
  return request('/market/watchlist')
}

export function getAnalysisHistory(symbol: string, asOf: string): Promise<MarketHistory & { source?: string; last_updated?: string; reason?: string }> {
  const params = new URLSearchParams({ as_of: asOf })
  const code = marketCode(symbol)
  const suffix = code.startsWith('6') ? 'SH' : 'SZ'
  return request(`/market-analysis/${encodeURIComponent(`${code}.${suffix}`)}/bars?${params}`, undefined, 60000)
}

export function getIndexHistory(symbol: string, start: string, end: string): Promise<MarketHistory & { source?: string; latest_datetime?: string }> {
  const params = new URLSearchParams({ interval: '1d', start, end })
  return request(`/market/indexes/${encodeURIComponent(symbol)}/bars?${params}`, undefined, 60000)
}


export function getMarketEnvironment(signal?: AbortSignal) {
  return request<import('../components/MarketEnvironment').Environment>('/market/environment', signal)
}

export interface MarketBreadth {
  status: 'available' | 'partial' | 'unavailable' | 'pending_verification'
  reason?: string
  trade_date?: string
  requested_trade_date?: string
  fallback_used?: boolean
  previous_trade_date?: string
  universe?: string
  universe_count?: number
  valid_count?: number
  missing_count?: number
  excluded_count?: number
  up_count?: number
  down_count?: number
  flat_count?: number
  advance_count?: number
  decline_count?: number
  unchanged_count?: number
  limit_up_count?: number
  limit_down_count?: number
  coverage_ratio?: number
  up_ratio?: number
  advance_ratio?: number
  advance_decline?: number
  advance_decline_ratio?: number
  up_down_ratio?: number | null
  source?: string
  fetched_at?: string
  limit_rule_version?: string
  basic_breadth?: { status?: string; source?: string }
  limit_breadth?: { status?: string; reason?: string }
}

export function getMarketBreadth(tradeDate: string, signal?: AbortSignal): Promise<MarketBreadth> {
  return request<MarketBreadth>(`/market/breadth?trade_date=${encodeURIComponent(tradeDate)}`, signal)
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

export function getFinalAnalysis(symbol: string, asOf = '2026-12-18T15:00:00+08:00', refresh = false, signal?: AbortSignal): Promise<FinalAnalysisReport> {
  const params = new URLSearchParams({ as_of: asOf, refresh: String(refresh) })
  return request<FinalAnalysisReport>(`/final-analysis/${encodeURIComponent(symbol)}?${params}`, signal, 210000)
}

export function getLatestAnalysis(symbol: string, signal: AbortSignal) {
  return request<FinalAnalysisReport | null>(`/final-analysis/${encodeURIComponent(symbol)}/latest`, signal)
}

export function getMarketAnalysis(symbol: string, signal: AbortSignal) {
  return request<import('../types/stage4d').MarketAnalysis>(`/market-analysis/${encodeURIComponent(symbol)}`, signal)
}

export function getKitPredictionIndex(signal?: AbortSignal) {
  return request<{ status: string; count: number; rejected_count: number; items: import('../types/stage4d').KitPredictionIndexItem[] }>(
    '/kit/predictions/index', signal,
  )
}

export function getKitPrediction(stockCode: string, anchor: string, usageType: KitPredictionUsage,
                                 signal?: AbortSignal): Promise<KitPredictionRecord | null> {
  const params = new URLSearchParams({ anchor, usage_type: usageType })
  return request<{ status: string; count: number; items: KitPredictionRecord[] }>(
    `/kit/predictions/${encodeURIComponent(stockCode)}?${params}`, signal,
  ).then(result => result.items[0] ?? null)
}

