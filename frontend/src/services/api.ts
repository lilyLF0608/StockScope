import type { HistoryResponse, Quote, SearchItem } from '../types/stock'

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

