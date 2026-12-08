import type { FetchStatus, IntelItem, IntelSourceFetchResult } from '../services/api'

export type DisplayFetchStatus = 'success' | 'partial_success' | 'failed' | 'skipped' | 'running' | 'unknown'

export function normalizeFetchStatus(status?: string): DisplayFetchStatus {
  if (status === 'success') return 'success'
  if (status === 'partial' || status === 'partial_success') return 'partial_success'
  if (status === 'failed') return 'failed'
  if (status === 'skipped') return 'skipped'
  if (status === 'running' || status === 'pending') return 'running'
  return 'unknown'
}

export function fetchStatusLabel(status?: FetchStatus | string): string {
  const normalized = normalizeFetchStatus(status)
  return ({
    success: '成功',
    partial_success: '部分成功',
    failed: '失败',
    skipped: '已跳过',
    running: '进行中',
    unknown: '暂无记录',
  } satisfies Record<DisplayFetchStatus, string>)[normalized]
}

export function sourceStatusLabel(result?: IntelSourceFetchResult): string {
  return result ? fetchStatusLabel(result.status) : '暂无记录'
}

export function friendlyFetchError(error?: string | null): string {
  if (!error) return ''
  const message = error.toLowerCase()
  if (message.includes('未配置') || message.includes('不调用 tavily')) return '未启用，已跳过本次搜索。'
  if (message.includes('ssl') || message.includes('eof') || message.includes('tls')) return '安全连接中断，请稍后重试。'
  if (message.includes('429') || message.includes('rate limit')) return '上游请求过于频繁，请稍后重试。'
  if (message.includes('timeout') || message.includes('timed out') || message.includes('超时')) return '数据源响应超时，请稍后重试。'
  if (message.includes('502') || message.includes('503') || message.includes('连接') || message.includes('connection')) return '数据源暂时不可用，请稍后重试。'
  return '本次未能完成抓取，请查看错误详情后重试。'
}

export interface ArticleTimeDisplay { label: string; value: string; fetchedAt?: string }

function displayTimestamp(value: string): string {
  if (!value) return '—'
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value
  const normalized = /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(value)
    ? `${value.replace(' ', 'T')}:00+08:00`
    : value
  const date = new Date(normalized)
  if (!Number.isFinite(date.getTime())) return '—'
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).format(date)
}

export function articleTimeDisplay(item: Pick<IntelItem, 'source' | 'published_at' | 'fetched_at'>): ArticleTimeDisplay {
  const value = displayTimestamp(item.published_at)
  if (item.source === 'tavily_search') {
    return {
      label: '网页时间（未核实）',
      value,
      fetchedAt: item.fetched_at ? `系统抓取于 ${displayTimestamp(item.fetched_at)}` : undefined,
    }
  }
  return { label: '发布时间', value }
}
