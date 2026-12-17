import type { PriceStatus } from '../types/market'

export const priceStatusLabel: Record<PriceStatus, string> = {
  live: '实时报价',
  recent_close: '最近收盘',
  historical: '历史行情',
  unavailable: '行情暂不可用',
}

export function priceSourceLabel(source: string | null): string {
  switch (source) {
    case 'sina_daily':
    case 'sina_index_daily':
      return '新浪历史行情'
    case 'sina_quote':
      return '新浪财经'
    case 'tencent_quote':
      return '腾讯财经'
    default:
      return source ?? '来源未知'
  }
}
