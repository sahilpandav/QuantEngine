import { lazy, Suspense, type ComponentProps } from 'react'
import { Loading } from './ui'

const LazyChart = lazy(() => import('./Chart'))

export function Chart(props: ComponentProps<typeof LazyChart>) {
  return (
    <Suspense fallback={<Loading />}>
      <LazyChart {...props} />
    </Suspense>
  )
}
