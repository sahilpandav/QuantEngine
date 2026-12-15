import { Comparison } from './Comparison'
import { Columns2 } from 'lucide-react'
import { Research } from './Research'
import { ScanSearch, ListChecks } from 'lucide-react'
import { Market } from './Data'
import { Workspace, type Selection } from './Workspace'
import { ChartCandlestick } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  Blocks,
  Database,
  History,
  LayoutGrid,
  Moon,
  PanelLeft,
  Sun,
  Waypoints,
} from 'lucide-react'
import { request, useCatalog, type Dataset, type Run, type Strategy } from './api'
import { day, label, Loading, Panel, pct, Problem, tone } from './ui'

const pages = {
  Overview: LayoutGrid,
  Backtesting: ChartCandlestick,
  'Market data': Database,
  Strategies: Blocks,
  Optimization: ScanSearch,
  Validation: ListChecks,
  Comparison: Columns2,
  'Run history': History,
}
type Page = keyof typeof pages

function Shell({
  page,
  navigate,
  children,
}: {
  page: Page
  navigate: (page: Page) => void
  children: ReactNode
}) {
  const [collapsed, collapse] = useState(false)
  const [light, theme] = useState(false)
  const health = useQuery({
    queryKey: ['health'],
    queryFn: () => request<{ status: string }>('health'),
    refetchInterval: 15000,
  })
  return (
    <div className={'shell' + (collapsed ? ' compact' : '') + (light ? ' light' : '')}>
      <aside>
        <div className="brand">
          <Waypoints size={26} />
          <span>QuantEngine</span>
        </div>
        <nav aria-label="Research">
          {(Object.keys(pages) as Page[]).map((name) => {
            const Icon = pages[name]
            return (
              <button
                key={name}
                aria-label={name}
                title={name}
                aria-current={name === page ? 'page' : undefined}
                onClick={() => navigate(name)}
              >
                <Icon size={17} />
                <span>{name}</span>
              </button>
            )
          })}
        </nav>
        <div className="aside-end">
          <Database size={16} />
          <span>Local workspace</span>
        </div>
      </aside>
      <div className="content">
        <header className="top">
          <button
            className="icon collapse"
            aria-label="Toggle navigation"
            onClick={() => collapse(!collapsed)}
          >
            <PanelLeft size={17} />
          </button>
          <span className="muted crumb">Research　/</span>
          <strong>{page}</strong>
          <span className="grow" />
          <span className="connection">
            <i className={health.isError ? 'offline' : ''} />
            {health.isError ? 'API offline' : health.data ? 'API connected' : 'Connecting'}
          </span>
          <button className="icon" aria-label="Change theme" onClick={() => theme(!light)}>
            {light ? <Moon size={17} /> : <Sun size={17} />}
          </button>
        </header>
        <main>
          {page !== 'Backtesting' && <h1>{page}</h1>}
          {children}
        </main>
      </div>
    </div>
  )
}

function HistoryTable({ runs, open }: { runs: Run[]; open: (selection: Selection) => void }) {
  if (!runs.length)
    return <p className="notice">No runs in this session. Completed runs will appear here.</p>
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Started · UTC</th>
            <th>Strategy</th>
            <th>Assets</th>
            <th>Status</th>
            <th>Return</th>
            <th>Details</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id}>
              <td>{run.created.slice(0, 19).replace('T', ' ')}</td>
              <td>{label(run.config.strategy)}</td>
              <td>{run.datasets.map((d) => d.symbol).join(', ')}</td>
              <td title={run.error ?? ''}>{label(run.status)}</td>
              <td className={tone(run.total_return)}>{pct(run.total_return)}</td>
              <td>
                <button className="link" onClick={() => open({ run })}>
                  Open run
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function DataTable({ datasets }: { datasets: Dataset[] }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>Asset</th>
            <th>Source</th>
            <th>Interval</th>
            <th>UTC dates</th>
            <th>Bars</th>
            <th>Gap events</th>
            <th>Adjustment</th>
          </tr>
        </thead>
        <tbody>
          {datasets.map((d) => (
            <tr key={d.id}>
              <td title={d.summary.content_sha256}>{d.symbol}</td>
              <td>{label(d.provider)}</td>
              <td>{d.interval}</td>
              <td>
                {day(d.summary.first_timestamp)} – {day(d.summary.last_timestamp)}
              </td>
              <td>{d.summary.candle_count}</td>
              <td>{d.gaps ?? 'Unchecked'}</td>
              <td>{label(d.adjustment)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Library({
  strategies,
  open,
}: {
  strategies: Strategy[]
  open: (selection: Selection) => void
}) {
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      {strategies.map((s) => (
        <Panel key={s.name} title={label(s.name)}>
          <div className="p-5 grid gap-3">
            <p>{s.description}</p>
            <p className="muted">{s.required_indicators.join(', ') || 'No indicators'}</p>
            {s.parameters.map((p) => (
              <div key={p.name} className="flex justify-between">
                <span>{label(p.name)}</span>
                <code>{p.name === 'threshold' ? pct(p.default) : p.default}</code>
              </div>
            ))}
            <button className="secondary" onClick={() => open({ strategy: s })}>
              Use strategy
            </button>
          </div>
        </Panel>
      ))}
    </div>
  )
}

export function App() {
  const [page, navigate] = useState<Page>('Backtesting')
  const [selection, select] = useState<Selection>({})
  function open(item: Selection) {
    select(item)
    navigate('Backtesting')
  }
  const { datasets, strategies, runs } = useCatalog()
  const error = datasets.error || strategies.error || runs.error
  const history = runs.data ?? []
  return (
    <Shell page={page} navigate={navigate}>
      {error ? (
        <Problem error={error} />
      ) : !datasets.data || !strategies.data || !runs.data ? (
        <Loading />
      ) : (
        <>
          {datasets.data.length > 0 && strategies.data.length > 0 && (
            <div className="stack" hidden={page !== 'Backtesting'}>
              <Workspace
                selection={selection}
                data={datasets.data}
                strategies={strategies.data}
                market={() => navigate('Market data')}
              />
            </div>
          )}
          {datasets.data.length > 0 && strategies.data.length > 0 && (
            <div hidden={page !== 'Optimization'}>
              <Research
                visible={page === 'Optimization'}
                data={datasets.data}
                strategies={strategies.data}
                replay={(draft) => open({ draft })}
              />
            </div>
          )}
          {datasets.data.length > 0 && strategies.data.length > 0 && (
            <div hidden={page !== 'Validation'}>
              <Research
                validation
                visible={page === 'Validation'}
                data={datasets.data}
                strategies={strategies.data}
                replay={(draft) => open({ draft })}
              />
            </div>
          )}
          {page === 'Backtesting' ||
          page === 'Optimization' ||
          page === 'Validation' ? null : page === 'Market data' ? (
            <>
              <Market data={datasets.data} select={(asset) => open({ asset })} />
              <Panel title="Session datasets">
                <DataTable datasets={datasets.data} />
              </Panel>
            </>
          ) : page === 'Strategies' ? (
            <Library open={open} strategies={strategies.data} />
          ) : page === 'Comparison' ? (
            <Comparison runs={history} />
          ) : page === 'Run history' ? (
            <Panel title="Session runs">
              <HistoryTable open={open} runs={history} />
            </Panel>
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-3">
                {Object.entries({
                  'Completed runs': history.filter((r) => r.status === 'completed').length,
                  Datasets: datasets.data.length,
                  Strategies: strategies.data.length,
                }).map(([name, value]) => (
                  <div className="panel p-5" key={name}>
                    <p className="muted">{name}</p>
                    <b className="text-2xl">{value}</b>
                  </div>
                ))}
              </div>
              <Panel
                title="Recent runs"
                action={
                  <button className="link" onClick={() => navigate('Backtesting')}>
                    New backtest
                  </button>
                }
              >
                <HistoryTable open={open} runs={history.slice(0, 5)} />
              </Panel>
            </>
          )}
        </>
      )}
    </Shell>
  )
}
