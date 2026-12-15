import type { Config } from './config'
import { useQuery } from '@tanstack/react-query'

export type Dataset = {
  id: string
  symbol: string
  provider: string
  interval: string
  adjustment: string
  summary: {
    candle_count: number
    first_timestamp: string
    last_timestamp: string
    content_sha256: string
  }
  gaps: number | null
}

export type Parameter = {
  name: string
  kind: 'int' | 'float'
  default: number
  minimum: number | null
  maximum: number | null
}

export type Strategy = {
  name: string
  description: string
  parameters: Parameter[]
  required_indicators: string[]
}

export type Run = {
  id: string
  created: string
  config: Config
  engine_version: string
  strategy_version: string
  datasets: Dataset[]
  status: 'queued' | 'running' | 'analyzing' | 'failed' | 'completed' | 'cancelled'
  completed: number
  total: number
  error: string | null
  total_return: number | null
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch('/api/v1/' + path, init)
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(
      body.detail || 'API unavailable (' + response.status + '). Check the local server.',
    )
  }
  return response.json() as Promise<T>
}

export function useCatalog() {
  const datasets = useQuery({
    queryKey: ['datasets'],
    queryFn: () => request<Dataset[]>('data/datasets'),
  })
  const strategies = useQuery({
    queryKey: ['strategies'],
    queryFn: () => request<Strategy[]>('strategies'),
  })
  const runs = useQuery({
    queryKey: ['runs'],
    queryFn: () => request<Run[]>('backtests'),
    refetchInterval: (query) => (query.state.data?.some(active) ? 1000 : 15000),
  })
  return { datasets, strategies, runs }
}

export function active(run: Run) {
  return ['queued', 'running', 'analyzing'].includes(run.status)
}

export type Candle = {
  timestamp: string
  open: number
  high: number
  low: number
  close: number
  volume: number
}
export type Fill = {
  order_id: number
  symbol: string
  timestamp: string
  side: 'buy' | 'sell'
  quantity: number
  price: number
  base_price: number
  fee: number
}
export type Mark = {
  timestamp: string
  equity: number
  cash: number
  market_value: number
  realized_pnl: number
  unrealized_pnl: number
  exposure: number
  allocations: Record<string, number>
  stale_marks: string[]
  units: Record<string, number>
}
export type Metrics = {
  final_equity: number
  total_return: number
  max_drawdown: number
  net_profit: number
  cagr: number | null
  sharpe: number | null
  sortino: number | null
  calmar: number | null
  annualized_volatility: number | null
  beta: number | null
  alpha: number | null
  benchmark_total_return: number | null
  benchmark_name: string | null
  stale_observations: number
  historical_var: number | null
  expected_shortfall: number | null
  drawdowns: Record<string, number>
  monthly_returns: Record<string, number>
  trades: {
    total_trades: number
    win_rate: number | null
    profit_factor: number | null
    commissions: number
    execution_drag: number
    total_transaction_costs: number
    asset_pnl: Record<string, number>
  }
}
export type Report = {
  run: Run
  result: {
    strategy_description: string
    diversification: {
      cash_weight: number | null
      concentration: number | null
      correlations: Record<string, Record<string, number | null>>
      observations: Record<string, Record<string, number>>
    }
    metrics: Metrics
    equity: Mark[]
    candles: Record<string, Candle[]>
    fills: Fill[]
    benchmark_equity: number[] | null
    sales: {
      symbol: string
      timestamp: string
      exit_price: number
      quantity: number
      average_entry_price: number
      realized_pnl: number
    }[]
    orders: {
      id: number
      symbol: string
      side: string
      status: string
      rejection_reason: string | null
    }[]
    decisions: { timestamp: string; symbol: string; reason: string }[]
  }
}
export const post = <T>(path: string, data?: unknown) =>
  request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
