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
  config: { strategy: string }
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
    throw new Error(body.detail || 'API unavailable (' + response.status + '). Check the local server.')
  }
  return response.json() as Promise<T>
}

export function useCatalog() {
  const datasets = useQuery({ queryKey: ['datasets'], queryFn: () => request<Dataset[]>('data/datasets') })
  const strategies = useQuery({ queryKey: ['strategies'], queryFn: () => request<Strategy[]>('strategies') })
  const runs = useQuery({
    queryKey: ['runs'], queryFn: () => request<Run[]>('backtests'),
    refetchInterval: query => query.state.data?.some(active) ? 1000 : 15000,
  })
  return { datasets, strategies, runs }
}

export function active(run: Run) {
  return ['queued', 'running', 'analyzing'].includes(run.status)
}
