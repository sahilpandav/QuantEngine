import { useMemo, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Database, ArrowRight } from 'lucide-react'
import { post, request, type Candle, type Dataset } from './api'
import { Chart } from './Plot'
import { day, label, Loading, Panel, Problem } from './ui'

export function Preview({
  asset,
  start,
  end,
}: {
  asset: Dataset
  start?: string | null
  end?: string | null
}) {
  const query = useQuery({
    queryKey: ['bars', asset.id],
    queryFn: () => request<Candle[]>('data/datasets/' + asset.id),
    staleTime: Infinity,
  })
  const bars = useMemo(
    () =>
      query.data?.filter(
        (b) => (!start || day(b.timestamp) >= start) && (!end || day(b.timestamp) <= end),
      ) ?? [],
    [query.data, start, end],
  )
  return (
    <Panel
      title={asset.symbol + '  ·  ' + asset.interval}
      action={
        <span className="tag">
          {label(asset.provider)} data · {bars.length} bars
        </span>
      }
    >
      {query.error ? (
        <Problem error={query.error} />
      ) : query.isPending ? (
        <Loading />
      ) : (
        <Chart mode="price" symbol={asset.symbol} bars={bars} />
      )}
    </Panel>
  )
}

export function Market({ data, select }: { data: Dataset[]; select: (d: Dataset) => void }) {
  const client = useQueryClient()
  const providers = useQuery({
    queryKey: ['providers'],
    queryFn: () => request<Record<string, string[]>>('data/providers'),
  })
  const [provider, setProvider] = useState('csv')
  const [chosen, choose] = useState(data[0].id)
  const asset = data.find((d) => d.id === chosen) ?? data[0]
  const add = useMutation({
    mutationFn: async (form: FormData) => {
      const symbol = String(form.get('symbol')).toUpperCase()
      const interval = String(form.get('interval'))
      if (provider === 'csv') {
        const file = form.get('csv') as File
        return request<Dataset>('data/upload?' + new URLSearchParams({ symbol, interval }), {
          method: 'POST',
          body: file,
          headers: { 'Content-Type': 'text/csv' },
        })
      }
      return post<Dataset>('data/download', {
        symbol,
        interval,
        provider,
        start: form.get('start'),
        end: form.get('end'),
        adjusted: form.has('adjusted'),
      })
    },
    onSuccess: async (dataset) => {
      await client.invalidateQueries({ queryKey: ['datasets'] })
      choose(dataset.id)
    },
  })
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    add.mutate(new FormData(event.currentTarget))
  }
  if (providers.error) return <Problem error={providers.error} />
  if (!providers.data) return <Loading />
  return (
    <div className="workspace">
      <Panel title="Add market data">
        <form className="fields" onSubmit={submit}>
          <label>
            Source
            <select value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="csv">CSV upload</option>
              <option value="binance">Binance spot</option>
              <option value="yahoo">Yahoo daily</option>
            </select>
          </label>
          <div className="pair">
            <label>
              Symbol
              <input
                name="symbol"
                required
                maxLength={24}
                placeholder={provider === 'binance' ? 'BTCUSDT' : 'ABC'}
              />
            </label>
            <label>
              Timeframe
              <select name="interval" key={provider}>
                {providers.data[provider].map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </label>
          </div>
          {provider === 'csv' ? (
            <>
              <label>
                OHLCV file
                <input type="file" name="csv" required accept=".csv" />
              </label>
              <small>
                UTF-8 with timestamp, open, high, low, close, volume. Include a UTC offset. Supply
                completed bars in ascending order. Duplicate timestamps are rejected.
              </small>
            </>
          ) : (
            <>
              <div className="pair">
                <label>
                  First date
                  <input name="start" type="date" required />
                </label>
                <label>
                  Last date
                  <input name="end" type="date" required />
                </label>
              </div>
              {provider === 'yahoo' && (
                <label className="inline">
                  <input name="adjusted" type="checkbox" defaultChecked />
                  Adjust for dividends
                </label>
              )}
              <small>
                Past dates only, inclusive. Yahoo OHLC already accounts for splits. Binance spot
                uses raw prices.
              </small>
            </>
          )}
          <button disabled={add.isPending} className="primary">
            <Database size={16} />
            {add.isPending ? 'Loading…' : 'Add dataset'}
          </button>
          {add.error && <Problem error={add.error} />}
          {add.data && (
            <small role="status">
              Loaded {add.data.summary.candle_count} validated bars for {add.data.symbol}.
            </small>
          )}
        </form>
      </Panel>
      <div className="stack">
        <div className="actions">
          <select
            aria-label="Preview dataset"
            className="grow"
            value={asset.id}
            onChange={(e) => choose(e.target.value)}
          >
            {data.map((d) => (
              <option key={d.id} value={d.id}>
                {d.symbol} · {d.interval} · {d.provider} · {d.id.slice(0, 6)}
              </option>
            ))}
          </select>
          <button className="secondary" onClick={() => select(asset)}>
            Use dataset <ArrowRight size={15} />
          </button>
        </div>
        <Preview asset={asset} />
        <small>
          Validated · {asset.gaps ?? 'Unchecked'} continuous-interval gap events ·{' '}
          {label(asset.adjustment)} adjustment. Exchange closures can appear as gaps. Yahoo session
          coverage is unchecked. No missing candles are filled.
        </small>
      </div>
    </div>
  )
}
