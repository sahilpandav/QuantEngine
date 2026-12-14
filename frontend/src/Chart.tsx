import { useEffect, useRef, useState } from 'react'
import {
  AreaSeries,
  CandlestickSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  type IChartApi,
  type UTCTimestamp,
} from 'lightweight-charts'
import { Camera, Maximize } from 'lucide-react'
import type { Candle, Report } from './api'
import { label } from './ui'

const stamp = (iso: string) => (Date.parse(iso) / 1000) as UTCTimestamp
type Mode = 'price' | 'equity' | 'drawdown' | 'exposure' | 'capital'
type Props = { bars: Candle[]; symbol: string; mode: Mode; report?: Report }

export default function Chart({ bars, symbol, mode, report }: Props) {
  const root = useRef<HTMLDivElement>(null)
  const chart = useRef<IChartApi | null>(null)
  const [cursor, setCursor] = useState('')
  const result = report?.result
  const isPrice = mode === 'price'
  useEffect(() => {
    if (!root.current || !bars.length) return
    const node = root.current
    const css = getComputedStyle(node)
    const color = (token: string) => css.getPropertyValue('--' + token).trim()
    const green = color('up'),
      red = color('down')
    const scheme = () => ({
      layout: {
        background: { type: ColorType.Solid as const, color: color('card') },
        textColor: color('muted'),
        fontSize: 11,
      },
      grid: { vertLines: { color: color('border') }, horzLines: { color: color('border') } },
    })
    const view = createChart(node, {
      ...scheme(),
      autoSize: true,
      rightPriceScale: { borderVisible: false },
      timeScale: {
        borderVisible: false,
        timeVisible: true,
        secondsVisible: false,
        minBarSpacing: 0.01,
      },
    })
    chart.current = view
    const observer = new MutationObserver(() => view.applyOptions(scheme()))
    observer.observe(node.closest('.shell')!, { attributes: true, attributeFilter: ['class'] })
    const captions = new Map<number, string>()
    if (isPrice) {
      const candles = view.addSeries(CandlestickSeries, {
        upColor: green,
        downColor: red,
        wickUpColor: green,
        wickDownColor: red,
        borderVisible: false,
        priceLineVisible: false,
        priceFormat: {
          type: 'price',
          precision: bars.some((b) => b.low < 1) ? 8 : 4,
          minMove: bars.some((b) => b.low < 1) ? 1e-8 : 1e-4,
        },
      })
      candles.setData(bars.map((b) => ({ ...b, time: stamp(b.timestamp) })))
      candles.priceScale().applyOptions({ scaleMargins: { top: 0.12, bottom: 0.25 } })
      const volume = view.addSeries(HistogramSeries, {
        priceScaleId: 'volume',
        priceFormat: { type: 'volume' },
        lastValueVisible: false,
        priceLineVisible: false,
      })
      volume.priceScale().applyOptions({ scaleMargins: { top: 0.83, bottom: 0 } })
      volume.setData(
        bars.map((b) => ({
          time: stamp(b.timestamp),
          value: b.volume,
          color: (b.close >= b.open ? green : red) + '68',
        })),
      )
      createSeriesMarkers(
        candles,
        (result?.fills ?? [])
          .filter((f) => f.symbol === symbol)
          .map((f) => ({
            time: stamp(f.timestamp),
            position: f.side === 'buy' ? 'belowBar' : 'aboveBar',
            shape: f.side === 'buy' ? 'arrowUp' : 'arrowDown',
            color: f.side === 'buy' ? green : red,
            text: label(f.side) + ' ' + Number(f.price.toPrecision(6)),
          })),
      )
      bars.forEach((b) =>
        captions.set(
          stamp(b.timestamp),
          [
            b.timestamp.slice(0, 16).replace('T', ' '),
            'O ' + b.open,
            'H ' + b.high,
            'L ' + b.low,
            'C ' + b.close,
            'Vol ' + b.volume,
          ].join('   '),
        ),
      )
    } else if (result) {
      const marks = result.equity
      const values =
        mode === 'drawdown'
          ? Object.values(result.metrics.drawdowns)
          : marks.map((m) =>
              mode === 'exposure' ? m.exposure : mode === 'capital' ? m.cash : m.equity,
            )
      const ratio = mode === 'drawdown' || mode === 'exposure'
      const accent = mode === 'drawdown' ? red : color('accent')
      const area = view.addSeries(AreaSeries, {
        lineColor: accent,
        topColor: accent + '36',
        bottomColor: accent + '02',
        lineWidth: 2,
        priceLineVisible: false,
        priceFormat: ratio
          ? {
              type: 'custom',
              minMove: 0.0001,
              formatter: (n: number) => (n * 100).toFixed(2) + '%',
            }
          : { type: 'price', minMove: 0.01, precision: 2 },
      })
      const second =
        mode === 'equity'
          ? result.benchmark_equity
          : mode === 'capital'
            ? marks.map((m) => m.market_value)
            : null
      area.setData(marks.map((m, i) => ({ time: stamp(m.timestamp), value: values[i] })))
      if (second) {
        const other = view.addSeries(LineSeries, {
          color: '#459fe8',
          lineWidth: 2,
          lineStyle: 2,
          priceLineVisible: false,
          lastValueVisible: false,
        })
        other.setData(marks.map((m, i) => ({ time: stamp(m.timestamp), value: second[i] })))
      }
      marks.forEach((m, i) =>
        captions.set(
          stamp(m.timestamp),
          m.timestamp.slice(0, 16).replace('T', ' ') +
            '   ' +
            (mode === 'capital' ? 'Cash' : label(mode)) +
            ' ' +
            (ratio ? (values[i] * 100).toFixed(2) + '%' : values[i].toFixed(2)) +
            (second
              ? '   ' + (mode === 'capital' ? 'Invested' : 'Benchmark') + ' ' + second[i].toFixed(2)
              : ''),
        ),
      )
    }
    const last = Array.from(captions.values()).at(-1) ?? ''
    setCursor(last)
    view.subscribeCrosshairMove((event) => setCursor(captions.get(Number(event.time)) ?? last))
    view.timeScale().fitContent()
    return () => {
      observer.disconnect()
      view.remove()
      chart.current = null
    }
  }, [bars, symbol, isPrice, mode, result])

  if (!bars.length) return <p className="notice">No candles in this date range.</p>
  function snapshot() {
    const link = document.createElement('a')
    link.download = symbol + '-' + mode + '.png'
    link.href = chart.current!.takeScreenshot().toDataURL()
    link.click()
  }
  return (
    <div className="plot">
      <div className="readout">
        <span>{cursor}</span>
        <button
          className="icon"
          aria-label="Fit chart"
          title="Fit chart"
          onClick={() => chart.current?.timeScale().fitContent()}
        >
          <Maximize size={14} />
        </button>
        <button
          className="icon"
          aria-label="Download chart"
          title="Download chart"
          onClick={snapshot}
        >
          <Camera size={15} />
        </button>
      </div>
      <div className="chart" ref={root} aria-label={label(mode) + ' chart'} />
      <div className="caption">
        <span>
          {isPrice
            ? 'OHLCV · UTC'
            : mode === 'equity' && result?.benchmark_equity
              ? 'Equity · Blue dashes show ' + result.metrics.benchmark_name
              : mode === 'capital'
                ? 'Cash · Blue dashes show invested value'
                : 'Portfolio · UTC'}
        </span>
        <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">
          Lightweight Charts™ © 2026 TradingView, Inc.
        </a>
      </div>
    </div>
  )
}
