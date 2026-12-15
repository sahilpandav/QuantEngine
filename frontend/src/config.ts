import { z } from 'zod'
import type { Dataset, Strategy } from './api'

const fraction = z.number().positive().max(1)
const cost = z.number().nonnegative()
export const schema = z.strictObject({
  datasets: z.array(z.string()).min(1).max(8),
  strategy: z.string(),
  parameters: z.record(z.string(), z.number()),
  start: z.iso.date().nullable(),
  end: z.iso.date().nullable(),
  initial_cash: z.number().positive().max(1e12),
  currency: z.string().regex(/^[A-Z]{3}$/),
  allocation_fraction: fraction.nullable(),
  periods_per_year: z.number().min(1).max(1000000),
  annual_risk_free_rate: z.number().gt(-1).max(10),
  confidence: fraction.lt(1),
  benchmark: z.enum(['cash', 'risk_free', 'buy_and_hold']).nullable(),
  execution: z.strictObject({
    commission_rate: cost.lt(1),
    fixed_commission: cost,
    slippage_rate: cost,
    fixed_slippage: cost,
    spread_rate: cost,
    delay_bars: z.int().nonnegative(),
    max_participation: fraction,
    impact_rate: cost.default(0),
  }),
  risk: z.strictObject({
    sizing: z.enum(['cash', 'fixed', 'risk', 'volatility']),
    fixed_units: z.number().positive().nullable(),
    risk_per_trade: fraction.nullable(),
    volatility_target: z.number().positive().nullable(),
    volatility_window: z.int().min(2),
    max_position_fraction: fraction,
    max_exposure: fraction,
    max_positions: z.int().positive().nullable(),
    stop_loss: fraction.lt(1).nullable(),
    take_profit: z.number().positive().nullable(),
    max_drawdown: fraction.nullable(),
    daily_loss_limit: fraction.nullable(),
  }),
})

export type Config = z.infer<typeof schema>
export function defaults(strategy: Strategy) {
  return Object.fromEntries(strategy.parameters.map((p) => [p.name, p.default]))
}

export function frequency(asset: Dataset) {
  const rates: Record<string, number> = {
    '1m': 525600,
    '5m': 105120,
    '15m': 35040,
    '1h': 8760,
    '1d': asset.provider === 'yahoo' ? 252 : 365,
  }
  return rates[asset.interval]
}

export function initial(data: Dataset[], strategies: Strategy[]): Config {
  const dataset = data.find((d) => d.symbol === 'SYNTH' && d.provider === 'fictional') ?? data[0]
  const strategy = strategies.find((s) => s.name === 'moving_average_crossover') ?? strategies[0]
  return {
    datasets: [dataset.id],
    strategy: strategy.name,
    parameters: defaults(strategy),
    start: null,
    end: null,
    initial_cash: 10000,
    currency: 'USD',
    allocation_fraction: null,
    risk: {
      sizing: 'cash',
      fixed_units: null,
      risk_per_trade: null,
      volatility_target: null,
      volatility_window: 20,
      max_position_fraction: 1,
      max_exposure: 1,
      max_positions: null,
      stop_loss: null,
      take_profit: null,
      max_drawdown: null,
      daily_loss_limit: null,
    },
    execution: {
      commission_rate: 0.001,
      fixed_commission: 0,
      slippage_rate: 0,
      fixed_slippage: 0,
      spread_rate: 0,
      delay_bars: 0,
      max_participation: 1,
      impact_rate: 0,
    },
    periods_per_year: frequency(dataset),
    annual_risk_free_rate: 0,
    confidence: 0.95,
    benchmark: 'cash',
  }
}

export function validate(value: unknown, data: Dataset[], strategies: Strategy[]): Config {
  const result = schema.safeParse(value)
  if (!result.success) {
    const issue = result.error.issues[0]
    throw Error(issue.path.join(' · ').replaceAll('_', ' ') + ' — ' + issue.message)
  }
  const c = result.data
  const sources = c.datasets.map((id) => data.find((d) => d.id === id))
  if (sources.some((d) => !d)) throw Error('Dataset unavailable. Reimport the original data.')
  if (
    new Set(sources.map((d) => d!.symbol)).size !== sources.length ||
    new Set(sources.map((d) => d!.interval)).size > 1
  )
    throw Error('Choose distinct assets with matching timeframes.')
  if (c.start && c.end && c.start > c.end) throw Error('Start must be on or before end.')
  const strategy = strategies.find((s) => s.name === c.strategy)
  if (!strategy || strategy.parameters.length !== Object.keys(c.parameters).length)
    throw Error('Invalid strategy or parameter list.')
  for (const p of strategy.parameters) {
    const n = c.parameters[p.name]
    if (
      !Number.isFinite(n) ||
      (p.kind === 'int' && !Number.isInteger(n)) ||
      (p.minimum != null && n < p.minimum) ||
      (p.maximum != null && n > p.maximum)
    )
      throw Error('Check ' + p.name)
  }
  if (c.parameters.short_window >= c.parameters.long_window)
    throw Error('Short window must be smaller than long window.')
  if (c.strategy === 'rsi_reversion' && c.parameters.lower >= c.parameters.recovery)
    throw Error('Lower RSI level must be below recovery.')
  if (
    c.execution.slippage_rate +
      c.execution.spread_rate / 2 +
      c.execution.impact_rate * Math.sqrt(c.execution.max_participation) >=
    1
  )
    throw Error('Reduce slippage, spread or impact.')
  const r = c.risk
  if (
    (r.sizing === 'fixed') !== (r.fixed_units != null) ||
    (r.sizing === 'risk') !== (r.risk_per_trade != null) ||
    (r.sizing === 'volatility') !== (r.volatility_target != null)
  )
    throw Error('Check position sizing inputs.')
  if (r.sizing === 'risk' && !r.stop_loss) throw Error('Risk sizing requires a stop loss.')
  return c
}

export function download(name: string, content: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
export const json = (name: string, value: unknown) =>
  download(name + '.json', JSON.stringify(value, null, 2), 'application/json')
export function csv(name: string, rows: object[]) {
  if (!rows.length) return
  const columns = Object.keys(rows[0])
  const cell = (v: unknown) =>
    '"' +
    String(v == null ? '' : typeof v === 'object' ? JSON.stringify(v) : v).replaceAll('"', '""') +
    '"'
  const lines = rows.map((row) =>
    columns.map((key) => cell(row[key as keyof typeof row])).join(','),
  )
  download(name + '.csv', [columns.join(','), ...lines].join('\r\n'), 'text/csv')
}
