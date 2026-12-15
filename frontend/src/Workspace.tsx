import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowRight,
  Download,
  FolderOpen,
  Play,
  RotateCcw,
  Save,
  SlidersHorizontal,
  Upload,
} from 'lucide-react'
import { active, post, request, type Dataset, type Report, type Run, type Strategy } from './api'
import { defaults, initial, json, validate, type Config } from './config'
import { Preview } from './Data'
import { Results } from './Results'
import { Settings } from './Settings'
import { label, Loading, Panel, Problem } from './ui'

export type Selection = { draft?: Config; run?: Run; asset?: Dataset; strategy?: Strategy }
type Props = { data: Dataset[]; strategies: Strategy[]; selection: Selection; market: () => void }
const savedKey = 'quantengine-config-v1'

export function Workspace({ data, strategies, selection, market }: Props) {
  const client = useQueryClient()
  const [config, setConfig] = useState(() => initial(data, strategies))
  const [changed, setChanged] = useState(false)
  const [id, select] = useState('')
  const [error, fail] = useState<Error | null>(null)
  const [message, notify] = useState('')
  const output = useRef<HTMLDivElement>(null)
  const file = useRef<HTMLInputElement>(null)
  const [revision, resetFields] = useState(0)
  const refresh = () => client.invalidateQueries({ queryKey: ['runs'] })
  const submit = useMutation({
    mutationFn: (c: Config) => post<Run>('backtests', c),
    onSuccess: (run) => {
      client.setQueryData(['run', run.id], run)
      select(run.id)
      setChanged(false)
      refresh()
    },
  })
  const status = useQuery({
    queryKey: ['run', id],
    enabled: !!id,
    queryFn: () => request<Run>('backtests/' + id + '/status'),
    refetchInterval: (q) => (q.state.data && active(q.state.data) ? 400 : false),
  })
  const done = status.data?.status === 'completed'
  const report = useQuery({
    queryKey: ['report', id],
    enabled: done,
    queryFn: () => request<Report>('backtests/' + id + '/report'),
    staleTime: Infinity,
  })
  useEffect(() => {
    if (done && report.data && window.matchMedia('(max-width:800px)').matches) {
      output.current?.scrollIntoView({ block: 'start' })
    }
  }, [done, report.data])
  const cancel = useMutation({
    mutationFn: () => post<Run>('backtests/' + id + '/cancel'),
    onSuccess: (run) => {
      client.setQueryData(['run', run.id], run)
      refresh()
    },
  })
  const running =
    submit.isPending || (!!id && (status.isPending || (!!status.data && active(status.data))))
  useEffect(() => {
    if (status.data && !active(status.data)) void client.invalidateQueries({ queryKey: ['runs'] })
  }, [client, status.data])

  function replace(c: Config, runId = '') {
    setChanged(false)
    setConfig(c)
    select(runId)
    fail(null)
    notify('')
    resetFields((v) => v + 1)
    submit.reset()
    cancel.reset()
  }
  useEffect(() => {
    const { run, asset, strategy } = selection
    if (selection.draft) return replace(selection.draft)
    if (run) {
      replace(run.config, run.id)
      return
    }
    if (asset) {
      replace(initial([asset], strategies))
    }
    if (strategy) replace({ ...config, strategy: strategy.name, parameters: defaults(strategy) })
  }, [selection])

  function edit(patch: Partial<Config>) {
    setChanged(!!id)
    setConfig({ ...config, ...patch })
    fail(null)
    notify('')
    submit.reset()
  }
  function check(action: (c: Config) => void, value: unknown = config) {
    try {
      fail(null)
      notify('')
      action(validate(value, data, strategies))
    } catch (e) {
      fail(e as Error)
    }
  }
  function load(text: string | null) {
    try {
      if (!text) throw Error('No browser configuration saved yet.')
      check(replace, JSON.parse(text))
    } catch (e) {
      fail(e as Error)
    }
  }
  const asset = data.find((d) => d.id === config.datasets[0])
  const strategy = strategies.find((s) => s.name === config.strategy)
  const issue = error || submit.error || cancel.error || status.error || report.error

  if (!asset || !strategy || config.datasets.some((id) => !data.some((d) => d.id === id)))
    return (
      <button onClick={() => replace(initial(data, strategies))}>
        Dataset unavailable · Reset configuration
      </button>
    )
  return (
    <>
      <div className="actions toolbar">
        <h1 className="grow">Backtesting</h1>
        <button
          className="icon"
          title="Reset configuration"
          aria-label="Reset configuration"
          disabled={running}
          onClick={() => replace(initial(data, strategies))}
        >
          <RotateCcw size={16} />
        </button>
        <button className="secondary" disabled={running} onClick={() => file.current?.click()}>
          <Upload size={15} />
          Import
        </button>
        <input
          type="file"
          hidden
          accept=".json"
          ref={file}
          onChange={async (e) => {
            const f = e.target.files?.[0]
            e.target.value = ''
            if (!f) return
            if (f.size > 1048576) return fail(Error('Configuration exceeds 1 MiB.'))
            try {
              load(await f.text())
            } catch (err) {
              fail(err as Error)
            }
          }}
        />
        <button className="secondary" onClick={() => check((c) => json('backtest-config', c))}>
          <Download size={15} />
          Export
        </button>
        {running && id ? (
          <button className="secondary" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
            Cancel run
          </button>
        ) : (
          <button className="primary" form="research" disabled={running}>
            <Play size={15} fill="currentColor" />
            Run backtest
          </button>
        )}
      </div>
      {issue && <Problem error={issue} />}
      <div className="workspace">
        <form
          className="panel settings"
          id="research"
          onSubmit={(e) => {
            e.preventDefault()
            check((c) => {
              select('')
              submit.mutate(c)
            })
          }}
        >
          <header className="bar">
            <h2 className="flex gap-2 items-center">
              <SlidersHorizontal size={16} /> Configuration
            </h2>
            <div className="flex">
              <button
                type="button"
                className="icon"
                disabled={running}
                onClick={() => load(localStorage.getItem(savedKey))}
                title="Load saved configuration"
                aria-label="Load saved configuration"
              >
                <FolderOpen size={16} />
              </button>
              <button
                type="button"
                className="icon"
                onClick={() =>
                  check((c) => {
                    localStorage.setItem(savedKey, JSON.stringify(c))
                    notify('Saved in this browser.')
                  })
                }
                title="Save configuration"
                aria-label="Save configuration"
              >
                <Save size={16} />
              </button>
            </div>
          </header>
          {message && (
            <small className="px-4" role="status">
              {message}
            </small>
          )}
          <fieldset disabled={running}>
            <Settings key={revision} c={config} data={data} strategies={strategies} change={edit} />
          </fieldset>
        </form>
        <div className="stack" ref={output}>
          {running && (
            <p className="notice panel" role="status">
              {status.data
                ? label(status.data.status) +
                  ' · ' +
                  status.data.completed +
                  ' / ' +
                  status.data.total +
                  ' timestamps'
                : 'Submitting backtest…'}
            </p>
          )}
          {status.data?.error && <Problem error={Error(status.data.error)} />}
          {status.data?.status === 'cancelled' && <p className="notice">Run cancelled.</p>}
          {changed && done && (
            <div className="bar panel">
              <span>Draft changed. Results below use the previous settings.</span>
              <button className="link" onClick={() => select('')}>
                Preview draft
              </button>
            </div>
          )}
          {done ? (
            report.data ? (
              <Results key={id} report={report.data} />
            ) : (
              !report.error && <Loading />
            )
          ) : (
            <>
              <Preview asset={asset} start={config.start} end={config.end} />
              <Panel
                title="Simulation assumptions"
                action={
                  <button className="link" onClick={market}>
                    Manage data <ArrowRight size={14} />
                  </button>
                }
              >
                <div className="assumptions">
                  <div>
                    <small>Signal rule</small>
                    <p>{strategy.description}</p>
                  </div>
                  <div>
                    <small>Execution</small>
                    <p>
                      Next open
                      {config.execution.delay_bars
                        ? ' + ' + config.execution.delay_bars + ' bars'
                        : ''}{' '}
                      · Long only
                    </p>
                  </div>
                  <div>
                    <small>Annualization</small>
                    <p>{config.periods_per_year} bars / year</p>
                  </div>
                  <div>
                    <small>Account</small>
                    <p>{config.currency} · Fractional units</p>
                  </div>
                </div>
              </Panel>
              <small>
                Preview of the first asset.{' '}
                {asset.provider === 'fictional' ? 'Fictional prices for learning. ' : ''}Run a
                backtest for portfolio results.
              </small>
            </>
          )}
          {config.datasets
            .map((key) => data.find((d) => d.id === key)!)
            .filter((d) => d.gaps !== 0)
            .map((d) => (
              <small key={d.id}>
                {d.symbol} · {d.gaps ?? 'Unchecked'} gap events. Verify your calendar and
                annualization assumptions.
              </small>
            ))}
        </div>
      </div>
    </>
  )
}
