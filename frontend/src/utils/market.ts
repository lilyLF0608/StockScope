export type ColorMode = 'red-up' | 'green-up'
export interface MarketColors { up: string; down: string; neutral: string }

// One semantic palette supplies quotes, chart series and CSS --up/--down.
const palette = { red: '#F04B55', green: '#19D995', neutral: '#91A0B5' } as const

export function marketColors(mode: ColorMode): MarketColors {
  return mode === 'red-up'
    ? { up: palette.red, down: palette.green, neutral: palette.neutral }
    : { up: palette.green, down: palette.red, neutral: palette.neutral }
}

export function directionColor(change: number, colors: MarketColors): string {
  return change > 0 ? colors.up : change < 0 ? colors.down : colors.neutral
}
