export type ColorMode = 'red-up' | 'green-up'
export interface MarketColors { up: string; down: string; neutral: string }

export function marketColors(mode: ColorMode): MarketColors {
  return mode === 'red-up'
    ? { up: '#FF453A', down: '#30D158', neutral: '#A1A1A6' }
    : { up: '#30D158', down: '#FF453A', neutral: '#A1A1A6' }
}

export function directionColor(change: number, colors: MarketColors): string {
  return change > 0 ? colors.up : change < 0 ? colors.down : colors.neutral
}
