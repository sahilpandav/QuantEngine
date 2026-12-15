import { expect, test } from 'vitest'
import { differences } from './Comparison'
import { parseValues } from './Research'
import { readPlan } from './Validation'
import type { Report } from './api'

test('rejects blank candidates and keeps fractional thresholds', () => {
  expect(parseValues('1, 0.05, -0.01')).toEqual([1, 0.05, -0.01])
  expect(() => parseValues('1,,3')).toThrow()
  expect(() => parseValues('NaN')).toThrow()
})

test('holdout and cost units survive form submission', () => {
  const fields = new FormData()
  fields.set('mode', 'holdout')
  fields.set('fee_bps', '12.5')
  fields.set('train_bars', '5')
  expect(readPlan(fields)).toMatchObject({ mode: 'holdout', train_bars: 5, fee_bps: 12.5 })
})

test('comparison flags incompatible periods, capital, inputs and costs', () => {
  const report = (id: string, stamp: string, cash: number, fee: number) =>
    ({
      run: {
        datasets: [{ id }],
        config: { initial_cash: cash, execution: { commission_rate: fee } },
      },
      result: { equity: [{ timestamp: stamp }] },
    }) as Report
  const a = report('one', '2025-01-01', 500, 0)
  expect(differences([a, a])).toEqual([])
  expect(differences([a, report('two', '2025-01-02', 600, 0.01)])).toEqual([
    'timestamps',
    'assets or input snapshots',
    'capital or currency',
    'execution costs or fills',
  ])
})
