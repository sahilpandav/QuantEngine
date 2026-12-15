import { useState } from 'react'
import { ChevronDown, Plus, X } from 'lucide-react'
import type { Dataset, Strategy } from './api'
import { defaults, frequency, type Config } from './config'
import { day, label } from './ui'

function Numeric({
  name,
  value,
  update,
  percent = false,
  optional,
  integer = false,
  min,
  max,
}: {
  name: string
  value: number | null
  percent?: boolean
  integer?: boolean
  min?: number
  max?: number
} & (
  | { optional?: false; update: (n: number) => void }
  | { optional: true; update: (n: number | null) => void }
)) {
  // Preserve partially typed decimals while editing. The request always stores fractions.
  const [editing, edit] = useState<string | null>(null)
  const scale = percent ? 100 : 1
  const display =
    value == null || Number.isNaN(value) ? '' : String(+(value * scale).toPrecision(14))
  return (
    <label>
      {name}
      {percent ? ' (%)' : ''}
      <input
        type="number"
        step={integer ? 1 : 'any'}
        min={min}
        max={max}
        required={!optional}
        placeholder={optional ? 'Auto / off' : ''}
        value={editing ?? display}
        onBlur={() => edit(null)}
        onChange={(e) => {
          const raw = e.target.value
          edit(raw)
          if (optional && raw === '') update(null)
          else update(raw === '' ? NaN : Number(raw) / scale)
        }}
      />
    </label>
  )
}

type Props = {
  c: Config
  data: Dataset[]
  strategies: Strategy[]
  change: (patch: Partial<Config>) => void
}
export function Settings({ c, data, strategies, change }: Props) {
  const strategy = strategies.find((s) => s.name === c.strategy)!
  const r = c.risk,
    ex = c.execution
  const risk = (patch: Partial<Config['risk']>) => change({ risk: { ...r, ...patch } })
  const assets = c.datasets.map((id) => data.find((d) => d.id === id)!)
  const available = data.filter((d) => !c.datasets.includes(d.id))
  function choose(index: number, id: string) {
    const ids = [...c.datasets]
    if (id) ids[index] = id
    else ids.splice(index, 1)
    const primary = data.find((d) => d.id === ids[0])!
    change({
      datasets: ids,
      ...(index === 0 ? { start: null, end: null, periods_per_year: frequency(primary) } : {}),
    })
  }
  const cost = (key: keyof Config['execution'], name: string, percent = true) => (
    <Numeric
      name={name}
      value={ex[key]}
      update={(n) => change({ execution: { ...ex, [key]: n } })}
      percent={percent}
      integer={key === 'delay_bars'}
      min={0}
    />
  )
  const limit = (
    key: Exclude<keyof Config['risk'], 'sizing'>,
    name: string,
    optional = true,
    percent = true,
  ) => (
    <Numeric
      name={name}
      value={r[key]}
      update={(n: number | null) => risk({ [key]: n })}
      percent={percent}
      optional={optional}
      integer={key === 'max_positions' || key === 'volatility_window'}
      min={0}
    />
  )
  return (
    <div className="fields">
      {assets.map((asset, i) => (
        <div className="flex items-end gap-2" key={i}>
          <label className="grow min-w-0">
            {i ? 'Additional asset' : 'Dataset'}
            <select value={asset.id} onChange={(e) => choose(i, e.target.value)}>
              {data.map((d) => (
                <option key={d.id} disabled={d !== asset && c.datasets.includes(d.id)} value={d.id}>
                  {d.symbol} · {d.interval} · {label(d.provider)}
                  {d.provider !== 'fictional' ? ' · ' + d.id.slice(0, 6) : ''}
                </option>
              ))}
            </select>
          </label>
          {i > 0 ? (
            <button
              type="button"
              className="icon"
              aria-label="Remove asset"
              onClick={() => choose(i, '')}
            >
              <X size={15} />
            </button>
          ) : (
            available.length > 0 &&
            assets.length < 8 && (
              <button
                type="button"
                className="secondary square"
                title="Add asset"
                aria-label="Add asset"
                onClick={() => choose(assets.length, available[0].id)}
              >
                <Plus size={16} />
              </button>
            )
          )}
        </div>
      ))}
      <div className="pair">
        <label>
          Start · UTC
          <input
            type="date"
            value={c.start ?? ''}
            onChange={(e) => change({ start: e.target.value || null })}
          />
        </label>
        <label>
          End · UTC
          <input
            type="date"
            value={c.end ?? ''}
            onChange={(e) => change({ end: e.target.value || null })}
          />
        </label>
      </div>
      <small>
        {day(assets[0].summary.first_timestamp)} – {day(assets[0].summary.last_timestamp)} · Blank
        uses full range
      </small>
      <label>
        Strategy
        <select
          value={c.strategy}
          onChange={(e) => {
            const next = strategies.find((s) => s.name === e.target.value)!
            change({ strategy: next.name, parameters: defaults(next) })
          }}
        >
          {strategies.map((s) => (
            <option key={s.name} value={s.name}>
              {label(s.name)}
            </option>
          ))}
        </select>
      </label>
      <div className="pair">
        {strategy.parameters.map((p) => (
          <Numeric
            key={strategy.name + p.name}
            name={label(p.name)}
            value={c.parameters[p.name]}
            integer={p.kind === 'int'}
            percent={p.name === 'threshold'}
            min={p.minimum ?? undefined}
            max={p.maximum ?? undefined}
            update={(n) => change({ parameters: { ...c.parameters, [p.name]: n } })}
          />
        ))}
      </div>
      <div className="pair">
        <Numeric
          name="Initial capital"
          value={c.initial_cash}
          update={(n) => change({ initial_cash: n })}
        />
        {cost('commission_rate', 'Commission')}
      </div>
      <label>
        Benchmark
        <select
          value={c.benchmark ?? ''}
          onChange={(e) => change({ benchmark: (e.target.value || null) as Config['benchmark'] })}
        >
          <option value="">None</option>
          <option value="cash">Cash · 0%</option>
          <option value="risk_free">Risk-free rate</option>
          <option value="buy_and_hold">Buy &amp; hold · {assets[0].symbol}</option>
        </select>
      </label>
      <details>
        <summary>
          Position sizing &amp; risk
          <ChevronDown size={15} />
        </summary>
        <label>
          Size by
          <select
            value={r.sizing}
            onChange={(e) => {
              const sizing = e.target.value as Config['risk']['sizing']
              risk({
                sizing,
                fixed_units: sizing === 'fixed' ? 1 : null,
                risk_per_trade: sizing === 'risk' ? 0.01 : null,
                volatility_target: sizing === 'volatility' ? 0.01 : null,
                stop_loss: sizing === 'risk' ? (r.stop_loss ?? 0.1) : r.stop_loss,
              })
            }}
          >
            <option value="cash">Available cash</option>
            <option value="fixed">Fixed units</option>
            <option value="risk">Risk per trade</option>
            <option value="volatility">Volatility target</option>
          </select>
        </label>
        <div className="pair">
          {r.sizing === 'fixed' && limit('fixed_units', 'Fixed units', false, false)}
          {r.sizing === 'risk' && limit('risk_per_trade', 'Trade risk', false)}
          {r.sizing === 'volatility' && (
            <>
              {limit('volatility_target', 'Target per bar', false)}
              {limit('volatility_window', 'Volatility bars', false, false)}
            </>
          )}
          <Numeric
            name="Cash budget"
            value={c.allocation_fraction}
            update={(n) => change({ allocation_fraction: n })}
            optional
            percent
          />
          {limit('max_positions', 'Max positions', true, false)}
          {limit('max_position_fraction', 'Per asset', false)}
          {limit('max_exposure', 'Exposure', false)}
          {limit('stop_loss', 'Stop loss', r.sizing !== 'risk')}
          {limit('take_profit', 'Take profit')}
          {limit('max_drawdown', 'Drawdown cap')}
          {limit('daily_loss_limit', 'Daily loss cap')}
        </div>
        <small>
          Blank limits are off. Automatic cash budgets divide cash across assets for cash sizing,
          and use all available cash for other methods.
        </small>
      </details>
      <details>
        <summary>
          Execution costs
          <ChevronDown size={15} />
        </summary>
        <div className="pair">
          {cost('fixed_commission', 'Fixed fee', false)}
          {cost('slippage_rate', 'Slippage')}
          {cost('fixed_slippage', 'Slip per unit', false)}
          {cost('spread_rate', 'Full spread')}
          {cost('delay_bars', 'Extra bars', false)}
          {cost('max_participation', 'Volume cap')}
          {cost('impact_rate', 'Impact at full volume')}
        </div>
        <small>
          Fractional long-only market orders at the next open plus delay. Participation uses prior
          volume. Impact scales with the square root of participation.
        </small>
      </details>
      <details>
        <summary>
          Analytics &amp; currency
          <ChevronDown size={15} />
        </summary>
        <div className="pair">
          <Numeric
            name="Bars per year"
            value={c.periods_per_year}
            update={(n) => change({ periods_per_year: n })}
          />
          <Numeric
            name="Risk-free p.a."
            value={c.annual_risk_free_rate}
            update={(n) => change({ annual_risk_free_rate: n })}
            percent
          />
          <Numeric
            name="VaR confidence"
            value={c.confidence}
            update={(n) => change({ confidence: n })}
            percent
          />
          <label>
            Currency
            <input
              value={c.currency}
              onChange={(e) => change({ currency: e.target.value.toUpperCase() })}
              required
              pattern="[A-Z]{3}"
            />
          </label>
        </div>
        <small>No FX conversion. Match bars per year to your market calendar.</small>
      </details>
    </div>
  )
}
