import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { Settings } from './Settings'
import type { Dataset, Strategy } from './api'
import { initial, validate } from './config'

const data: Dataset[] = [
  {
    id: 'abc',
    provider: 'fictional',
    symbol: 'DEMO',
    interval: '1d',
    gaps: 0,
    adjustment: 'unknown',
    summary: {
      candle_count: 8,
      first_timestamp: '2025-01-01',
      last_timestamp: '2025-01-08',
      content_sha256: 'test',
    },
  },
]
const strategies: Strategy[] = [
  {
    name: 'moving_average_crossover',
    required_indicators: ['SMA'],
    description: 'Cross',
    parameters: [
      { name: 'short_window', minimum: 1, maximum: null, kind: 'int', default: 2 },
      { name: 'long_window', minimum: 2, maximum: null, kind: 'int', default: 3 },
    ],
  },
  { name: 'buy_and_hold', required_indicators: [], description: 'Hold', parameters: [] },
]
const config = initial(data, strategies)
afterEach(cleanup)

test('RSI entry must be below recovery, even when both are in range', () => {
  const strategy: Strategy = {
    name: 'rsi_reversion',
    description: 'Reversion',
    required_indicators: ['Wilder RSI'],
    parameters: [
      { name: 'window', minimum: 2, maximum: null, kind: 'int', default: 14 },
      { name: 'lower', minimum: 0, maximum: 100, kind: 'float', default: 30 },
      { name: 'recovery', minimum: 0, maximum: 100, kind: 'float', default: 50 },
    ],
  }
  const draft = initial(data, [strategy])
  const read = (lower: number) =>
    validate({ ...draft, parameters: { ...draft.parameters, lower } }, data, [strategy])
  expect(read(49).parameters.lower).toBe(49)
  expect(() => read(50)).toThrow(/recovery/)
  expect(() => read(51)).toThrow(/recovery/)
})

test('rejects repeated symbols, mixed timeframes and unaffordable execution rates', () => {
  const second = { ...data[0], id: 'second' }
  const pair = { ...config, datasets: ['abc', 'second'] }
  expect(() => validate(pair, [...data, second], strategies)).toThrow(/distinct/)
  const hourly = { ...second, symbol: 'OTHER', interval: '1h' }
  expect(() => validate(pair, [...data, hourly], strategies)).toThrow(/timeframes/)
  const execution = {
    ...config.execution,
    max_participation: 0.25,
    impact_rate: 1.6,
    spread_rate: 0.4,
  }
  expect(() => validate({ ...config, execution }, data, strategies)).toThrow(/impact/)
  execution.max_participation = 0.16
  expect(validate({ ...config, execution }, data, strategies).execution).toEqual(execution)
})

test('percent fields send decimal rates only once and strategy selection clears parameters', () => {
  const change = vi.fn()
  render(<Settings c={config} change={change} data={data} strategies={strategies} />)
  const fee = screen.getByRole('spinbutton', { name: 'Commission (%)' })
  expect((fee as HTMLInputElement).value).toBe('0.1')
  fireEvent.change(fee, { target: { value: '0.25' } })
  expect(change.mock.lastCall?.[0].execution.commission_rate).toBe(0.0025)
  fireEvent.change(screen.getByRole('combobox', { name: 'Strategy' }), {
    target: { value: 'buy_and_hold' },
  })
  expect(change).toHaveBeenLastCalledWith({ strategy: 'buy_and_hold', parameters: {} })
})

test('JSON config round-trip preserves rates and rejects invalid imports before submission', () => {
  const read = (v: unknown) => validate(v, data, strategies)
  expect(read(JSON.parse(JSON.stringify(config)))).toEqual(config)
  expect(() => read({ ...config, datasets: ['missing'] })).toThrow(/unavailable/)
  expect(() => read({ ...config, parameters: { short_window: 3, long_window: 3 } })).toThrow(
    /Short window/,
  )
  expect(() => read({ ...config, execution: { ...config.execution, commission_rate: 1 } })).toThrow(
    /commission/,
  )
  expect(() =>
    read({ ...config, risk: { ...config.risk, sizing: 'risk', risk_per_trade: 0.01 } }),
  ).toThrow(/stop loss/)
  expect(() => read({ ...config, extra: true })).toThrow()
})
