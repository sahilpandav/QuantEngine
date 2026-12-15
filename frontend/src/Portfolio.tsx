import { useState } from 'react'
import type { Report } from './api'
import { Panel, pct } from './ui'

export function Portfolio({ report }: { report: Report }) {
  const { equity, diversification: d, metrics } = report.result
  const [index, choose] = useState(equity.length - 1)
  const mark = equity[index]
  const symbols = report.run.datasets.map((d) => d.symbol)
  return (
    <Panel title="Portfolio analysis">
      <div className="fields">
        <label>
          Holdings at {mark.timestamp} · {index + 1} / {equity.length}
          <input
            type="range"
            min={0}
            max={equity.length - 1}
            value={index}
            onChange={(e) => choose(+e.target.value)}
          />
        </label>
        <small>
          Cash {mark.cash.toFixed(2)} · Exposure {pct(mark.exposure)} · Realized{' '}
          {mark.realized_pnl.toFixed(2)} · Unrealized {mark.unrealized_pnl.toFixed(2)}
        </small>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Asset</th>
              <th>Held units</th>
              <th>Weight</th>
              <th>Full-run net P&amp;L</th>
            </tr>
          </thead>
          <tbody>
            {symbols.map((s) => (
              <tr key={s}>
                <td>
                  {s}
                  {mark.stale_marks.includes(s) ? ' · stale' : ''}
                </td>
                <td>{Number((mark.units[s] ?? 0).toPrecision(8))}</td>
                <td>{pct(mark.allocations[s] ?? 0)}</td>
                <td>{(metrics.trades.asset_pnl[s] ?? 0).toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="fields">
        <small>
          Final cash weight {pct(d.cash_weight)} · Invested concentration{' '}
          {d.concentration?.toFixed(3) ?? '—'} · 1 means one holding. Cash is excluded from
          concentration.
        </small>
      </div>
      <details>
        <summary>Asset return correlations</summary>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Asset</th>
                {symbols.map((s) => (
                  <th key={s}>{s}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {symbols.map((s) => (
                <tr key={s}>
                  <th>{s}</th>
                  {symbols.map((t) => (
                    <td key={t}>
                      {d.correlations[s][t]?.toFixed(3) ?? '—'} ({d.observations[s][t]})
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <small>
          Full-period close returns. Counts use matching start and end timestamps. At least three
          intervals and nonconstant series required.
        </small>
      </details>
    </Panel>
  )
}
