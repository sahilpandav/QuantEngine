import type { Report } from './api'
import { label, pct } from './ui'

function escapeText(s: string) {
  return s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
}
function block(title: string, value: unknown) {
  return (
    '<details><summary>' +
    title +
    '</summary><pre>' +
    escapeText(JSON.stringify(value, null, 2)) +
    '</pre></details>'
  )
}

function chart(title: string, line: number[], percent = false) {
  const min = Math.min(...line),
    max = Math.max(...line)
  const fmt = (n: number) => (percent ? pct(n) : n.toFixed(2))
  const points = line
    .map(
      (v, i) =>
        `${10 + (i * 880) / (line.length - 1)},${166 - ((v - min) * 154) / (max - min || 1)}`,
    )
    .join(' ')
  return `<h2>${title} · ${fmt(min)} to ${fmt(max)}</h2><svg viewBox="0 0 900 180" role="img" aria-label="${title}"><polyline fill="none" stroke="#6352c9" stroke-width="2.5" points="${points}"/></svg>`
}

export function htmlReport({ run, result }: Report) {
  const m = result.metrics
  const text = escapeText
  const { drawdowns, trades, ...metrics } = m
  const summary = Object.entries(metrics).filter(([, v]) => v === null || typeof v !== 'object')
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
 <title>QuantEngine · ${text(run.id)}</title>
 <style>body{max-width:920px;margin:3rem auto;padding:0 5%;font:16px/1.55 system-ui;color:#20203a}
 small,footer{color:#59596c}b{font-size:1.4rem}h2,summary{margin-top:1.8rem;font-weight:600}
 svg,pre{background:#f3f3fa;border-radius:8px}summary{cursor:pointer}pre{white-space:pre-wrap;padding:1rem;overflow-wrap:anywhere}
 table,svg{width:100%}td,th{text-align:left;padding:.4rem;border-bottom:1px solid #ddd}footer{margin:2rem 0}</style>
 <body><small>QuantEngine ${text(run.engine_version)} · Generated ${new Date().toISOString()} · ${text(run.id)}</small>
 <h1>${text(label(run.config.strategy))} · ${text(run.datasets.map((d) => d.symbol).join(', '))}</h1>
 <p>${text(result.strategy_description)}</p><p>${text(result.equity[0].timestamp)} – ${text(result.equity.at(-1)!.timestamp)}</p>
 <b>${text(run.config.currency)} ${m.final_equity.toFixed(2)} · ${pct(m.total_return)} return · ${pct(m.max_drawdown)} max drawdown</b>
 ${chart(
   'Equity',
   result.equity.map((m) => m.equity),
 )}${chart('Drawdown', Object.values(drawdowns), true)}
 <p>${trades.total_trades} closed trades · ${result.fills.length} fills · ${trades.total_transaction_costs.toFixed(2)} costs</p>
 <h2>Metrics</h2><p>Rates are fractions. A dash indicates an undefined or unavailable value.</p>
 <table>${summary.map(([k, v]) => '<tr><th>' + text(label(k)) + '</th><td>' + text(String(v ?? '—')) + '</td></tr>').join('')}</table>
 <p>Long-only next-open orders plus configured delay. Participation uses the previous completed volume. Costs include commissions and adverse price changes. Charts space observations equally.</p>
 ${block('Execution assumptions', run.config.execution)}${block('Dataset identity and adjustment', run.datasets)}${block('Full configuration', run.config)}${block('Trade statistics', trades)}${block('Fill history', result.fills)}${block('Portfolio diagnostics', result.diversification)}
 <footer>Strategy digest ${text(run.strategy_version)}. Historical simulation with candle-level fills. Fictional samples only illustrate mechanics. Missing marks, unprocessed corporate actions, short samples and repeated trials can distort results. No guarantee of future performance.</footer></body></html>`
}
