import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { App } from './App'
import { pct } from './ui'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('shows the API catalog and distinguishes missing results from zero', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string) =>
      Response.json(
        path.endsWith('strategies')
          ? [
              {
                name: 'example_rule',
                description: 'From the registry',
                parameters: [],
                required_indicators: [],
              },
            ]
          : path.endsWith('health')
            ? { status: 'ok' }
            : [],
      ),
    ),
  )
  render(
    <QueryClientProvider client={new QueryClient()}>
      <App />
    </QueryClientProvider>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Strategies' }))
  expect(await screen.findByText('From the registry')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Run history' }))
  expect(screen.getByText(/No runs/)).toBeTruthy()
  expect(pct(null)).toBe('—')
  expect(pct(0)).toBe('0.00%')
  expect(pct(0.001)).toBe('0.10%')
})
