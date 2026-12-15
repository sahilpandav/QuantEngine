import { useState } from 'react'
import { Download } from 'lucide-react'
import type { Report } from './api'
import { Chart } from './Plot'
import { Portfolio } from './Portfolio'
import { htmlReport } from './htmlReport'
import { csv, download, json } from './config'
import { label, Panel, pct, tone } from './ui'

const number = (v: number | null) =>
  v == null
    ? '—'
    : v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const precise = (v: number) => Number(v.toPrecision(9))
const modes = ['equity', 'price', 'drawdown', 'exposure', 'capital'] as const

function Trades({ report }: { report: Report }) {
  const [filter, setFilter] = useState('')
  const [reverse, toggle] = useState(false)
  const result = report.result
  const rows = result.fills.filter((f) =>
    [f.symbol, f.side, f.timestamp, String(f.order_id)].some((v) =>
      v.toLowerCase().includes(filter.trim().toLowerCase()),
    ),
  )
  if (reverse) rows.reverse()
  return (
    <Panel
      title={'Trade history · ' + result.fills.length + ' fills'}
      action={
        <button className="secondary" onClick={() => csv('fills', rows)} disabled={!rows.length}>
          <Download size={14} />
          CSV
        </button>
      }
    >
      {result.fills.length > 0 ? (
        <>
          <div className="p-4">
            <input
              aria-label="Filter fills"
              placeholder="Filter by asset, side, date or order"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          <div className="scroll ledger">
            <table>
              <thead>
                <tr>
                  <th>
                    <button onClick={() => toggle(!reverse)}>UTC {reverse ? '↓' : '↑'}</button>
                  </th>
                  <th>Order</th>
                  <th>Asset</th>
                  <th>Side</th>
                  <th>Units</th>
                  <th>Base</th>
                  <th>Fill</th>
                  <th>Fee</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((f, i) => (
                  <tr key={i}>
                    <td>{f.timestamp.replace('T', ' ').replace('Z', '')}</td>
                    <td>#{f.order_id}</td>
                    <td>{f.symbol}</td>
                    <td className={f.side === 'buy' ? 'positive' : 'negative'}>{label(f.side)}</td>
                    <td>{precise(f.quantity)}</td>
                    <td>{precise(f.base_price)}</td>
                    <td>{precise(f.price)}</td>
                    <td>{precise(f.fee)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!rows.length && <p className="notice">No matching fills.</p>}
        </>
      ) : (
        <p className="notice">
          No fills. Check the signal window, cash, gap risk and order decisions below.
        </p>
      )}
      {result.sales.length > 0 && (
        <details>
          <summary>Realized sales · {result.sales.length}</summary>
          <div className="scroll ledger">
            <table>
              <thead>
                <tr>
                  <th>Sold at · UTC</th>
                  <th>Asset</th>
                  <th>Units</th>
                  <th>Avg entry</th>
                  <th>Exit</th>
                  <th>Net P&amp;L</th>
                </tr>
              </thead>
              <tbody>
                {result.sales.map((s, i) => (
                  <tr key={i}>
                    <td>{s.timestamp}</td>
                    <td>{s.symbol}</td>
                    <td>{precise(s.quantity)}</td>
                    <td>{precise(s.average_entry_price)}</td>
                    <td>{precise(s.exit_price)}</td>
                    <td className={tone(s.realized_pnl)}>{number(s.realized_pnl)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      <details>
        <summary>Orders &amp; risk decisions · {result.orders.length} orders</summary>
        <div className="scroll ledger">
          <table>
            <tbody>
              {result.orders.map((o) => (
                <tr key={o.id}>
                  <td>#{o.id}</td>
                  <td>{o.symbol}</td>
                  <td>{label(o.side)}</td>
                  <td>{label(o.status)}</td>
                  <td>{label(o.rejection_reason ?? '')}</td>
                </tr>
              ))}
              {result.decisions.map((d, i) => (
                <tr key={'risk' + i}>
                  <td colSpan={2}>{d.timestamp}</td>
                  <td>{d.symbol}</td>
                  <td colSpan={2}>{label(d.reason)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Panel>
  )
}

export function Results({ report }: { report: Report }) {
  const { result, run } = report,
    m = result.metrics,
    t = m.trades
  const [mode, setMode] = useState<(typeof modes)[number]>('equity')
  const [symbol, setSymbol] = useState(run.datasets[0].symbol)
  const last = result.equity.at(-1)!
  const stats = [
    ['Final equity', number(m.final_equity), 'Cash plus the marked value of open positions', ''],
    [
      'Total return',
      pct(m.total_return),
      'Final equity divided by starting capital, minus one',
      tone(m.total_return),
    ],
    [
      'Max drawdown',
      pct(m.max_drawdown),
      'Largest decline from a prior equity peak',
      m.max_drawdown ? 'negative' : '',
    ],
    [
      'Sharpe',
      number(m.sharpe),
      'Annualized excess return divided by annualized sample volatility',
      '',
    ],
  ]
  const more: Record<string, string | number> = {
    'Initial capital': number(run.config.initial_cash),
    'Net profit': number(m.net_profit),
    CAGR: pct(m.cagr),
    'Annual volatility': pct(m.annualized_volatility),
    Sortino: number(m.sortino),
    Calmar: number(m.calmar),
    'Closed trades': t.total_trades,
    'Win rate': pct(t.win_rate),
    'Profit factor': number(t.profit_factor),
    'Total costs': number(t.total_transaction_costs),
    Commissions: number(t.commissions),
    'Execution drag': number(t.execution_drag),
    Benchmark: pct(m.benchmark_total_return),
    'Annual alpha': pct(m.alpha),
    Beta: number(m.beta),
    'Historical VaR': pct(m.historical_var),
    'Expected shortfall': pct(m.expected_shortfall),
    Exposure: pct(last.exposure),
    Cash: number(last.cash),
    'Realized P&L': number(last.realized_pnl),
    'Open P&L': number(last.unrealized_pnl),
  }
  return (
    <div className="stack">
      <div className="runline">
        <strong>
          {label(run.config.strategy)} · {run.datasets.map((d) => d.symbol).join(', ')}
        </strong>
        <span className="muted">
          {run.datasets.some((d) => d.provider === 'fictional') ? 'Fictional data · ' : ''}
          {run.config.currency} · {run.id.slice(0, 8)}
        </span>
      </div>
      <div className="stats">
        {stats.map(([key, val, hint, color]) => (
          <div className="panel" key={key} title={hint}>
            <small>{key}</small>
            <b className={color}>{val}</b>
          </div>
        ))}
      </div>
      <div className="panel">
        <div className="bar tabs">
          {modes.map((name) => (
            <button key={name} aria-pressed={mode === name} onClick={() => setMode(name)}>
              {name === 'price' ? 'Candles' : name === 'capital' ? 'Cash & invested' : label(name)}
            </button>
          ))}
          {mode === 'price' && run.datasets.length > 1 && (
            <select
              aria-label="Chart asset"
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
            >
              {run.datasets.map((d) => (
                <option key={d.id}>{d.symbol}</option>
              ))}
            </select>
          )}
        </div>
        <Chart bars={result.candles[symbol]} symbol={symbol} report={report} mode={mode} />
        <details>
          <summary>Performance &amp; portfolio metrics</summary>
          <dl className="metrics">
            {Object.entries(more).map(([key, val]) => (
              <div key={key}>
                <dt>{key}</dt>
                <dd>{val}</dd>
              </div>
            ))}
          </dl>
          <small>
            — is undefined or unavailable. Annualized values can be misleading on short or irregular
            samples. A trade is counted when a position returns to zero.
          </small>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Asset</th>
                  <th>Final weight</th>
                  <th>Net contribution</th>
                </tr>
              </thead>
              <tbody>
                {run.datasets.map((d) => (
                  <tr key={d.id}>
                    <td>{d.symbol}</td>
                    <td>{pct(last.allocations[d.symbol] ?? 0)}</td>
                    <td>{number(t.asset_pnl[d.symbol] ?? 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>
      {m.stale_observations > 0 && (
        <small>
          {m.stale_observations} {m.stale_observations === 1 ? 'snapshot' : 'snapshots'} used stale
          marks. Check timestamp alignment before interpreting annualized statistics.
        </small>
      )}
      <Portfolio report={report} />
      <Trades report={report} />
      <div className="actions">
        <button className="secondary" onClick={() => json('report-' + run.id, report)}>
          <Download size={15} />
          Report JSON
        </button>
        <button
          className="secondary"
          onClick={() =>
            download('research-' + run.id + '.html', htmlReport(report), 'text/html;charset=utf-8')
          }
        >
          HTML report
        </button>
        <button className="secondary" onClick={() => csv('metrics', [{ ...m, ...t }])}>
          Metrics CSV
        </button>
        <button className="secondary" onClick={() => json('config-' + run.id, run.config)}>
          Run config
        </button>
        <button className="secondary" onClick={() => json('metrics-' + run.id, m)}>
          Metrics JSON
        </button>
        <button className="secondary" onClick={() => csv('equity', result.equity)}>
          Equity CSV
        </button>
      </div>
    </div>
  )
}
