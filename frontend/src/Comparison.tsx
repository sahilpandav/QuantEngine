import { useState } from 'react'
import { useQueries } from '@tanstack/react-query'
import { request, type Report, type Run } from './api'
import { label, Loading, Panel, pct, Problem } from './ui'

const colors = ['#9876ff', '#1fb9a2', '#e5983e', '#599bf5']
const name = (r: Run) => label(r.config.strategy) + ' · ' + r.id.slice(0, 6)

export function differences(reports: Report[]) {
  const issues: string[] = []
  const compare = (what: string, get: (r: Report) => unknown) => {
    if (new Set(reports.map((r) => JSON.stringify(get(r)))).size > 1) issues.push(what)
  }
  compare('timestamps', (r) => r.result.equity.map((m) => m.timestamp))
  compare('assets or input snapshots', (r) => r.run.datasets.map((d) => d.id))
  compare('capital or currency', (r) => [r.run.config.initial_cash, r.run.config.currency])
  compare('execution costs or fills', (r) => r.run.config.execution)
  compare('risk or allocation', (r) => [r.run.config.risk, r.run.config.allocation_fraction])
  compare('annualization, benchmark or risk-free rate', (r) => [
    r.run.config.periods_per_year,
    r.run.config.benchmark,
    r.run.config.annual_risk_free_rate,
  ])
  compare('engine or strategy code', (r) => [r.run.engine_version, r.run.strategy_version])
  return issues
}

function Curves({ reports, drawdown = false }: { reports: Report[]; drawdown?: boolean }) {
  const lines = reports.map((r) =>
    drawdown ? Object.values(r.result.metrics.drawdowns) : r.result.equity.map((m) => m.equity),
  )
  const low = Math.min(...lines.flat()),
    high = Math.max(...lines.flat())
  const marks = reports[0].result.equity
  const fmt = (x: number) => (drawdown ? pct(x) : x.toFixed(2))
  return (
    <Panel title={drawdown ? 'Drawdown' : 'Equity · ' + reports[0].run.config.currency}>
      <div className="fields">
        <svg
          viewBox="0 0 560 185"
          fill="currentColor"
          role="img"
          aria-label={drawdown ? 'Combined drawdowns' : 'Combined equity'}
          fontSize="11"
        >
          <text x="0" y="16">
            {fmt(high)}
          </text>
          <text x="0" y="178">
            {fmt(low)}
          </text>
          {lines.map((line, i) => (
            <polyline
              key={i}
              fill="none"
              stroke={colors[i]}
              strokeWidth="2"
              strokeDasharray={i ? `${i * 4} 3` : undefined}
              points={line
                .map(
                  (v, j) =>
                    `${95 + (460 * j) / (line.length - 1)},${175 - (165 * (v - low)) / (high - low || 1)}`,
                )
                .join(' ')}
            >
              <title>{name(reports[i].run)}</title>
            </polyline>
          ))}
        </svg>
        <small className="flex justify-between">
          <span>{marks[0].timestamp}</span>
          <span>{marks.at(-1)!.timestamp}</span>
        </small>
      </div>
    </Panel>
  )
}

function Combined({ reports }: { reports: Report[] }) {
  const warnings = differences(reports)
  return (
    <>
      {warnings.length > 0 && (
        <p className="panel notice negative" role="alert">
          Different {warnings.join(', ')}. Interpret levels and ratios with care.
        </p>
      )}
      <Panel title="Performance comparison">
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  'Run',
                  'Parameters',
                  'Capital',
                  'Final equity',
                  'Return',
                  'Max drawdown',
                  'Volatility',
                  'Sharpe',
                  'Closed trades',
                  'Win rate',
                  'Total costs',
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {reports.map(({ run, result: { metrics: m } }, i) => (
                <tr key={run.id}>
                  <td style={{ color: colors[i] }}>{name(run)}</td>
                  <td>
                    {Object.entries(run.config.parameters)
                      .map(([k, v]) => label(k) + ' ' + v)
                      .join(' · ') || '—'}
                  </td>
                  <td>
                    {run.config.currency} {run.config.initial_cash}
                  </td>
                  <td>{m.final_equity.toFixed(2)}</td>
                  <td>{pct(m.total_return)}</td>
                  <td>{pct(m.max_drawdown)}</td>
                  <td>{pct(m.annualized_volatility)}</td>
                  <td>{m.sharpe?.toFixed(2) ?? '—'}</td>
                  <td>{m.trades.total_trades}</td>
                  <td>{pct(m.trades.win_rate)}</td>
                  <td>{m.trades.total_transaction_costs.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      {warnings.includes('timestamps') ? (
        <small>Use identical observation times for curve overlays.</small>
      ) : (
        <>
          <div className="actions">
            {reports.map(({ run }, i) => (
              <b key={run.id} style={{ color: colors[i] }}>
                {name(run)}
              </b>
            ))}
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            {new Set(reports.map((r) => r.run.config.currency)).size === 1 ? (
              <Curves reports={reports} />
            ) : (
              <small>Equity overlays require matching currencies.</small>
            )}
            <Curves reports={reports} drawdown />
          </div>
          <small>
            Equally spaced observations. Identical curves overlap. Dashes in the table indicate
            undefined ratios.
          </small>
        </>
      )}
    </>
  )
}

export function Comparison({ runs }: { runs: Run[] }) {
  const [ids, choose] = useState<string[]>([])
  const completed = runs.filter((r) => r.status === 'completed')
  const selected = ids.filter((id) => completed.some((r) => r.id === id))
  const queries = useQueries({
    queries: selected.map((id) => ({
      queryKey: ['report', id],
      queryFn: () => request<Report>('backtests/' + id + '/report'),
      staleTime: Infinity,
    })),
  })
  const error = queries.find((q) => q.error)?.error
  return (
    <>
      <Panel title="Compare completed runs" action={<small>{selected.length} / 4 selected</small>}>
        <div className="fields max-h-72 overflow-auto">
          {completed.length < 2 && <p>Complete at least two backtests to compare their results.</p>}
          {completed.map((r) => (
            <label key={r.id} className="inline">
              <input
                type="checkbox"
                checked={selected.includes(r.id)}
                disabled={!selected.includes(r.id) && selected.length >= 4}
                onChange={(e) =>
                  choose(
                    e.target.checked ? [...selected, r.id] : selected.filter((id) => id !== r.id),
                  )
                }
              />
              {name(r)} · {r.datasets.map((d) => d.symbol).join(', ')} · {r.created.slice(0, 19)}{' '}
              UTC · {pct(r.total_return)}
            </label>
          ))}
        </div>
      </Panel>
      {error ? (
        <Problem error={error} />
      ) : (
        queries.length >= 2 &&
        (queries.some((q) => !q.data) ? (
          <Loading />
        ) : (
          <Combined reports={queries.map((q) => q.data!)} />
        ))
      )}
    </>
  )
}
