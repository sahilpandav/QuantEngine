import type { ReactNode } from 'react'
import { AlertTriangle, LoaderCircle } from 'lucide-react'

export const label = (text: string) =>
  text.replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase())
export const day = (stamp: string) => stamp.slice(0, 10)
export const pct = (n: number | null) => (n == null ? '—' : (n * 100).toFixed(2) + '%')
export const tone = (n: number | null) => (!n ? '' : n > 0 ? 'positive' : 'negative')

export function Loading() {
  return (
    <p className="notice" role="status">
      <LoaderCircle className="animate-spin" size={17} /> Loading research data…
    </p>
  )
}

export function Problem({ error }: { error: Error }) {
  return (
    <p className="notice negative" role="alert">
      <AlertTriangle size={17} />
      {error.message}
    </p>
  )
}

export function Panel({
  title,
  action,
  children,
}: {
  title: string
  action?: ReactNode
  children: ReactNode
}) {
  return (
    <section className="panel">
      <header className="bar">
        <h2>{title}</h2>
        {action}
      </header>
      {children}
    </section>
  )
}
