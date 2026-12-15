import { PlanFields, readPlan, ValidationResults, type ValidationReport } from './Validation'
import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { active, post, request, type Dataset, type Run, type Strategy } from './api'
import { initial, json, validate, type Config } from './config'
import { Settings } from './Settings'
import { day, label, Panel, pct, Problem } from './ui'

export type Trial = {
  parameters: Config['parameters']
  total_return: number
  max_drawdown: number
  trades: number
  sharpe: number | null
  sortino: number | null
  calmar: number | null
  cagr: number | null
  score: number | null
  excluded: string | null
}
type StudyRun = Run & { search: { objective: string; method: string; seed: number } }
type Ranking = { run: StudyRun; result: { start: string; end: string; trials: Trial[] } }
type Props = {
  data: Dataset[]
  strategies: Strategy[]
  replay: (draft: Config) => void
  visible: boolean
  validation?: boolean
}
export const number = (value: number | null) =>
  value == null ? '—' : Number(value.toPrecision(4)).toString()
export const settings = (trial: Trial) =>
  Object.entries(trial.parameters)
    .map(([key, v]) => label(key) + ' ' + v)
    .join(' · ') || 'Fixed rule'

export function parseValues(text: string) {
  const items = text.split(',').map((s) => s.trim())
  if (items.some((s) => !s || !Number.isFinite(Number(s))))
    throw Error('Enter numbers separated by commas.')
  return items.map(Number)
}

function Sensitivity({ trials }: { trials: Trial[] }) {
  const scores = trials.flatMap((t) => (t.score === null || t.excluded ? [] : [t.score]))
  if (!scores.length)
    return <p className="notice">No eligible trial. Check warm-up, filters and objective.</p>
  const low = Math.min(...scores),
    high = Math.max(...scores)
  const keys = Object.keys(trials[0].parameters)
  const xKey = keys.find((k) => new Set(trials.map((t) => t.parameters[k])).size > 1) ?? keys[0]
  const xs = [...new Set(trials.map((t) => t.parameters[xKey]))].sort((a, b) => a - b)
  const groups = new Map<string, Map<number, Trial>>()
  for (const t of trials) {
    const id =
      keys
        .filter((k) => k !== xKey)
        .map((k) => label(k) + ' ' + t.parameters[k])
        .join(' · ') || 'Score'
    if (!groups.has(id)) groups.set(id, new Map())
    groups.get(id)!.set(t.parameters[xKey], t)
  }
  const maxX = Math.max(0.0001, ...trials.map((t) => t.max_drawdown))
  const minY = Math.min(0, ...trials.map((t) => t.total_return)),
    maxY = Math.max(0, ...trials.map((t) => t.total_return))
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Panel title="Parameter sensitivity">
        <p className="notice">
          Deeper shading means a higher eligible score. Dashes mark missing or excluded trials.
        </p>
        <div className="scroll max-h-72">
          <table>
            <thead>
              <tr>
                <th>{xKey ? label(xKey) : 'Rule'}</th>
                {xs.map((x) => (
                  <th key={x ?? 'fixed'}>{x ?? 'Fixed'}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[...groups].map(([id, group]) => (
                <tr key={id}>
                  <th>{id}</th>
                  {xs.map((x) => {
                    const t = group.get(x),
                      v = t?.excluded ? null : (t?.score ?? null)
                    return (
                      <td
                        key={x ?? 'fixed'}
                        title={t ? settings(t) : 'Untried'}
                        style={{
                          background:
                            v === null
                              ? ''
                              : `rgba(126,96,238,${0.12 + (0.55 * (v - low)) / (high - low || 1)})`,
                        }}
                      >
                        {number(v)}
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      <Panel title="Return vs maximum drawdown">
        <svg
          viewBox="0 0 420 196"
          role="img"
          aria-label="Risk and return by trial"
          className="w-full text-[11px]"
          fill="currentColor"
        >
          <path d="M70 18 V160 H393" stroke="currentColor" fill="none" opacity=".4" />
          <text x="60" y="22" textAnchor="end">
            {pct(maxY)}
          </text>
          <text x="60" y="160" textAnchor="end">
            {pct(minY)}
          </text>
          <text x="70" y="182">
            0%
          </text>
          <text x="220" y="182" textAnchor="middle">
            Drawdown
          </text>
          <text x="394" y="182" textAnchor="end">
            {pct(maxX)}
          </text>
          {trials.map((t, i) => (
            <circle
              key={i}
              cx={70 + (320 * t.max_drawdown) / maxX}
              cy={160 - (140 * (t.total_return - minY)) / (maxY - minY || 1)}
              r="4"
              fill={t.excluded ? 'var(--muted)' : 'var(--accent)'}
            >
              <title>
                {settings(t)} · {pct(t.total_return)} return · {pct(t.max_drawdown)} drawdown
              </title>
            </circle>
          ))}
        </svg>
      </Panel>
    </div>
  )
}

function Rankings({ report, replay }: { report: Ranking; replay: Props['replay'] }) {
  const { run, result } = report
  const best = result.trials.find((t) => !t.excluded)
  return (
    <>
      <Panel
        title="In-sample rankings"
        action={
          <button className="link" onClick={() => json('optimization', report)}>
            Export JSON
          </button>
        }
      >
        <div className="fields">
          <small>
            {label(run.config.strategy)} · {run.datasets.map((d) => d.symbol).join(', ')} ·{' '}
            {day(result.start)} – {day(result.end)} · {result.trials.length} trials ·{' '}
            {label(run.search.method)} · Seed {run.search.seed}
          </small>
          {best && (
            <b>
              {settings(best)} · {label(run.search.objective)} {number(best.score)}
            </b>
          )}
          <small>
            Selected on these dates. More trials increase the chance of a lucky winner. Reserve
            later observations for validation.
          </small>
        </div>
        <div className="scroll max-h-96">
          <table>
            <thead>
              <tr>
                {[
                  'Rank',
                  'Parameters',
                  'Score',
                  'Return',
                  'Drawdown',
                  'Trades',
                  'Sharpe',
                  'Sortino',
                  'CAGR',
                  'Calmar',
                  'Replay',
                ].map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {result.trials.map((t, i) => (
                <tr key={i}>
                  <td>{t.excluded || i + 1}</td>
                  <td>{settings(t)}</td>
                  <td>{number(t.score)}</td>
                  <td>{pct(t.total_return)}</td>
                  <td>{pct(t.max_drawdown)}</td>
                  <td>{t.trades}</td>
                  <td>{number(t.sharpe)}</td>
                  <td>{number(t.sortino)}</td>
                  <td>{pct(t.cagr)}</td>
                  <td>{number(t.calmar)}</td>
                  <td>
                    <button
                      className="link"
                      onClick={() => replay({ ...run.config, parameters: t.parameters })}
                    >
                      Use in backtest
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
      <Sensitivity trials={result.trials} />
    </>
  )
}

export function Research({ data, strategies, replay, visible, validation }: Props) {
  const [config, set] = useState(() => initial(data, strategies))
  const [ranges, edit] = useState<Record<string, string>>({
    short_window: '3, 5, 8',
    long_window: '15, 20, 30',
  })
  const [id, select] = useState('')
  const [issue, fail] = useState<Error | null>(null)
  const route = validation ? 'validation' : 'optimization'
  const path = route + '/' + id
  const submit = useMutation({
    mutationFn: (body: unknown) => post<Run>(route, body),
    onSuccess: (r) => select(r.id),
  })
  const status = useQuery({
    queryKey: [route, id],
    enabled: !!id,
    queryFn: () => request<Run>(path),
    refetchInterval: (q) => (q.state.data && active(q.state.data) ? 400 : false),
  })
  const cancel = useMutation({
    mutationFn: () => post(path + '/cancel'),
    onSuccess: () => status.refetch(),
  })
  const report = useQuery({
    queryKey: [route, id, 'report'],
    enabled: status.data?.status === 'completed',
    queryFn: () => request<Ranking | ValidationReport>(path + '/report'),
    staleTime: Infinity,
  })
  const busy =
    submit.isPending || (!!id && (status.isPending || (!!status.data && active(status.data))))
  const error = issue || submit.error || status.error || report.error || cancel.error
  const rule = strategies.find((s) => s.name === config.strategy)!

  return (
    <div className="workspace">
      <form
        className="panel settings"
        onSubmit={(e) => {
          e.preventDefault()
          try {
            const f = new FormData(e.currentTarget)
            const search = {
              ranges: Object.fromEntries(
                rule.parameters.map((p) => [
                  p.name,
                  parseValues(ranges[p.name] ?? String(config.parameters[p.name])),
                ]),
              ),
              method: f.get('method'),
              objective: f.get('objective'),
              seed: Number(f.get('seed')),
              max_trials: Number(f.get('max_trials')),
              workers: Number(f.get('workers')),
              min_trades: Number(f.get('min_trades')),
              max_drawdown: Number(f.get('max_drawdown')) / 100,
            }
            const body = {
              config: validate(config, data, strategies),
              search,
              ...(validation ? { plan: readPlan(f) } : {}),
            }
            fail(null)
            select('')
            cancel.reset()
            submit.mutate(body)
          } catch (err) {
            fail(err as Error)
          }
        }}
      >
        <header className="bar">
          <h2>{validation ? 'Validation' : 'Parameter search'}</h2>
          {busy && id ? (
            <button type="button" className="secondary" onClick={() => cancel.mutate()}>
              Cancel
            </button>
          ) : (
            <button className="primary" disabled={busy}>
              {validation ? 'Validate' : 'Optimize'}
            </button>
          )}
        </header>
        <fieldset disabled={busy}>
          <div className="fields">
            {validation && <PlanFields />}
            <div className="pair">
              <label>
                Method
                <select name="method">
                  <option value="grid">Grid</option>
                  <option value="random">Random</option>
                </select>
              </label>
              <label>
                Objective
                <select name="objective">
                  {['sharpe', 'sortino', 'calmar', 'cagr', 'total_return'].map((s) => (
                    <option value={s} key={s}>
                      {label(s)}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <small>
              Comma-separated candidates replace the base settings below. Enter rates as fractions.
              Scores use raw units.
            </small>
            {rule.parameters.map((p) => (
              <label key={p.name}>
                {label(p.name)} candidates
                <input
                  required
                  value={ranges[p.name] ?? String(config.parameters[p.name])}
                  onChange={(e) => edit({ ...ranges, [p.name]: e.target.value })}
                />
              </label>
            ))}
            <div className="pair">
              <label>
                Max trials
                <input
                  name="max_trials"
                  type="number"
                  required
                  min="1"
                  max="128"
                  defaultValue="32"
                />
              </label>
              <label>
                Seed
                <input
                  name="seed"
                  type="number"
                  required
                  min="0"
                  max="4294967295"
                  defaultValue="42"
                />
              </label>
              <label>
                Workers
                <input name="workers" type="number" required min="1" max="4" defaultValue="1" />
              </label>
              <label>
                Min closed trades
                <input name="min_trades" type="number" required min="0" defaultValue="0" />
              </label>
              <label>
                Max drawdown (%)
                <input
                  name="max_drawdown"
                  type="number"
                  step="any"
                  required
                  min="0"
                  max="100"
                  defaultValue="100"
                />
              </label>
            </div>
          </div>
          <h2 className="bar">Base simulation</h2>
          {visible && (
            <Settings
              c={config}
              data={data}
              strategies={strategies}
              change={(patch) => {
                if (patch.strategy) edit({})
                set({ ...config, ...patch })
              }}
            />
          )}
        </fieldset>
      </form>
      <div className="stack">
        {error && <Problem error={error} />}
        {status.data?.error && <Problem error={Error(status.data.error)} />}
        {status.data && (
          <div role="status" className="panel bar">
            <span>
              {label(status.data.status)} · {status.data.completed} / {status.data.total}{' '}
              {validation ? 'steps' : 'trials'}
            </span>
            <progress value={status.data.completed} max={status.data.total || 1} />
          </div>
        )}
        {report.data ? (
          'folds' in report.data.result ? (
            <ValidationResults report={report.data as ValidationReport} />
          ) : (
            <Rankings report={report.data as Ranking} replay={replay} />
          )
        ) : (
          <Panel title={validation ? 'Test on later data' : 'Search the training period'}>
            <div className="fields">
              <p>
                {validation
                  ? 'Select the full period, including testing dates. Only earlier training bars determine each choice.'
                  : 'Choose a strategy and training dates under Base simulation.'}{' '}
                Grid tests every combination. Random draws without replacement up to the trial
                limit.
              </p>
              <small>
                Scores use simulated fills after costs. Results belong to the last submitted
                settings. Fictional series are for practice.
              </small>
            </div>
          </Panel>
        )}
      </div>
    </div>
  )
}
