import { useState } from 'react'
import { json } from './config'
import { label, Panel, pct } from './ui'
import type { Run } from './api'
import type { Trial } from './Research'

export type ValidationReport = {
  run: Run & {
    plan: { mode: string; samples: number; block: number; fee_bps: number; slip_bps: number }
    search: { objective: string; seed: number }
  }
  result: {
    folds: { start: string; split: string; end: string; train: Trial; test: Trial }[]
    linked_return: number
    profitable_fraction: number
    changes: number
    unused_bars: number
    equity: Record<string, number>
    distribution: {
      p05: number
      median: number
      p95: number
      loss_frequency: number
      counts: number[]
      edges: number[]
    }
    regime_means: Record<string, number | null>
    stress_returns: Record<string, number>
  }
}

export function PlanFields() {
  const [mode, choose] = useState('rolling')
  return (
    <>
      <label>
        Validation method
        <select name="mode" value={mode} onChange={(e) => choose(e.target.value)}>
          <option value="rolling">Rolling windows</option>
          <option value="expanding">Expanding windows</option>
          <option value="holdout">Single holdout</option>
        </select>
      </label>
      <div className="pair">
        <label>
          Training bars
          <input type="number" name="train_bars" min="2" defaultValue="90" required />
        </label>
        {mode === 'holdout' ? (
          <small>Test all remaining bars</small>
        ) : (
          <label>
            Test bars
            <input type="number" name="test_bars" min="2" defaultValue="45" required />
          </label>
        )}
        <label>
          Simulations
          <input type="number" name="samples" min="20" max="2000" defaultValue="500" required />
        </label>
        <label>
          Block length
          <input type="number" name="block" min="1" max="500" defaultValue="5" required />
        </label>
        <label>
          Extra fee (bp)
          <input
            type="number"
            name="fee_bps"
            step="any"
            min="0"
            max="1000"
            defaultValue="10"
            required
          />
        </label>
        <label>
          Extra slip (bp)
          <input
            type="number"
            name="slip_bps"
            step="any"
            min="0"
            max="1000"
            defaultValue="10"
            required
          />
        </label>
      </div>
      <small>
        100 bp = 1%. Allow enough test bars for a fresh strategy warm-up. Each fold repeats the
        search below.
      </small>
    </>
  )
}

export function readPlan(f: FormData) {
  return {
    mode: f.get('mode'),
    train_bars: Number(f.get('train_bars')),
    test_bars: Number(f.get('test_bars') ?? 45),
    block: Number(f.get('block')),
    samples: Number(f.get('samples')),
    fee_bps: Number(f.get('fee_bps')),
    slip_bps: Number(f.get('slip_bps')),
  }
}

export function ValidationResults({ report }: { report: ValidationReport }) {
  const { run, result: r } = report
  const d = r.distribution,
    p = run.plan
  const values = Object.values(r.equity)
  const lo = Math.min(...values),
    hi = Math.max(...values)
  const bars = { base: r.linked_return, ...r.stress_returns }
  const max = Math.max(...Object.values(bars).map(Math.abs)) || 1
  const stamp = (s: string) => s.slice(0, 16).replace('T', ' ')
  return (
    <>
      <Panel
        title="Out-of-sample results"
        action={
          <button className="link" onClick={() => json('validation', report)}>
            Export JSON
          </button>
        }
      >
        <div className="fields">
          <small>
            {label(p.mode)} · {label(run.config.strategy)} ·{' '}
            {run.datasets.map((x) => x.symbol).join(', ')} · {label(run.search.objective)} · Seed{' '}
            {run.search.seed}
          </small>
          <b>
            {pct(r.linked_return)} linked return · {pct(r.profitable_fraction)} positive windows ·{' '}
            {r.changes} parameter changes
          </b>
          <small>
            Fresh cash and warm-up each window. Open positions marked at the end. Returns linked
            without boundary trades. {r.unused_bars} unused trailing bars. Historical results can
            change when market conditions shift.
          </small>
          <svg
            role="img"
            aria-label="Linked out-of-sample equity"
            viewBox="0 0 540 140"
            fill="currentColor"
            fontSize="11"
          >
            <text x="0" y="16">
              {hi.toFixed(2)}
            </text>
            <text x="0" y="134">
              {lo.toFixed(2)}
            </text>
            <polyline
              stroke="var(--accent)"
              strokeWidth="2"
              fill="none"
              points={values
                .map(
                  (v, i) =>
                    `${85 + (450 * i) / (values.length - 1)},${130 - (115 * (v - lo)) / (hi - lo || 1)}`,
                )
                .join(' ')}
            />
          </svg>
          <small>Linked equity · {run.config.currency} · equally spaced observations · UTC</small>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  'Train from',
                  'Test from',
                  'Through',
                  'Selected parameters',
                  'Training return',
                  'Test return',
                  'Test drawdown',
                  'Trades',
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {r.folds.map((f) => (
                <tr key={f.split}>
                  <td>{stamp(f.start)}</td>
                  <td>{stamp(f.split)}</td>
                  <td>{stamp(f.end)}</td>
                  <td>
                    {Object.entries(f.train.parameters)
                      .map(([k, v]) => label(k) + ' ' + v)
                      .join(' · ') || 'Fixed rule'}
                  </td>
                  <td>{pct(f.train.total_return)}</td>
                  <td>{pct(f.test.total_return)}</td>
                  <td>{pct(f.test.max_drawdown)}</td>
                  <td>{f.test.trades}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title="Monte Carlo · block bootstrap">
          <div className="fields">
            <small>
              {p.samples} resampled paths · {p.block} returns per block · {pct(d.loss_frequency)}{' '}
              ended below initial capital
            </small>
            <div className="flex gap-1 items-end h-28">
              {d.counts.map((n, i) => (
                <div
                  className="flex-1 rounded-t"
                  key={i}
                  style={{
                    background: 'var(--accent)',
                    height: (100 * n) / Math.max(...d.counts) + '%',
                  }}
                  title={pct(d.edges[i]) + ' to ' + pct(d.edges[i + 1]) + ' · ' + n + ' paths'}
                />
              ))}
            </div>
            <small className="flex justify-between">
              <span>{pct(d.edges[0])}</span>
              <span>Terminal return</span>
              <span>{pct(d.edges.at(-1)!)}</span>
            </small>
            <p>
              5th / median / 95th · {pct(d.p05)} / {pct(d.median)} / {pct(d.p95)}
            </p>
            <small>
              Empirical percentiles of resampled test returns. Dependence beyond a block may be
              lost. These paths cannot establish future odds or significance.
            </small>
          </div>
        </Panel>
        <Panel title="Cost sensitivity">
          <div className="fields">
            <small>
              Extra {p.fee_bps} bp commission and {p.slip_bps} bp slippage tested separately, then
              together with one extra bar of delay.
            </small>
            {Object.entries(bars).map(([k, v]) => (
              <div key={k}>
                <div className="flex justify-between">
                  {label(k)} <b>{pct(v)}</b>
                </div>
                <div
                  className="h-2 mt-1"
                  style={{
                    width: (Math.abs(v) / max) * 100 + '%',
                    background: v < 0 ? '#e37575' : '#38ae90',
                  }}
                />
              </div>
            ))}
            <small>
              Bar length shows absolute return. Regime means group test returns by the same bar’s{' '}
              {run.datasets[0].symbol} close change.
            </small>
            <p>
              {Object.entries(r.regime_means)
                .map(([k, v]) => label(k) + ' ' + pct(v))
                .join(' · ')}
            </p>
          </div>
        </Panel>
      </div>
    </>
  )
}
