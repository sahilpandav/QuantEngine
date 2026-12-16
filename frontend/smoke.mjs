// Start with an activated Python environment and free local ports 8000 and 5173.
import { strict as assert } from 'node:assert'
import { spawn } from 'node:child_process'
import { readFile } from 'node:fs/promises'
import { setTimeout as wait } from 'node:timers/promises'
import { chromium } from 'playwright-core'

const url = 'http://127.0.0.1:5173'
const api = 'http://127.0.0.1:8000/api/v1'
const external = process.env.QE_EXTERNAL === '1'
const service = external
  ? null
  : spawn('python', ['-m', 'uvicorn', 'backend.main:app', '--log-level', 'warning'], {
      cwd: '..',
      windowsHide: true,
      stdio: 'inherit',
    })
const vite = external
  ? null
  : spawn(
      process.execPath,
      ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--strictPort'],
      { windowsHide: true, stdio: 'inherit' },
    )
let browser, page
try {
  let ready = false
  for (let n = 0; n < 90; n++) {
    if (!external && (service.exitCode !== null || vite.exitCode !== null))
      throw Error('Server exited. Check ports and environment.')
    if (
      (await fetch(api + '/health')
        .then((r) => r.ok)
        .catch(() => false)) &&
      (await fetch(url)
        .then((r) => r.ok)
        .catch(() => false))
    ) {
      ready = true
      break
    }
    await wait(500)
  }
  assert.ok(ready, 'Local API and Vite did not become ready')
  if (!external) {
    assert.equal(service.exitCode, null)
    assert.equal(vite.exitCode, null)
  }
  browser = await chromium.launch({ channel: process.env.QE_BROWSER || 'chrome', headless: true })
  page = await browser.newPage({ viewport: { width: 1440, height: 970 } })
  page.setDefaultTimeout(8500)
  const errors = []
  page.on('pageerror', (err) => {
    errors.push(err.message)
    console.error(err)
  })
  const button = (name) => page.getByRole('button', { name, exact: true })
  const field = (name) =>
    ['Dataset', 'Size by', 'Benchmark', 'Strategy'].includes(name)
      ? page.getByRole('combobox', { name, exact: true })
      : page.getByLabel(name, { exact: true })
  async function capture(name) {
    if (process.env.QE_SCREENSHOTS) await page.screenshot({ path: 'dist/' + name + '.png' })
  }
  // A cold Vite cache may need to bundle dependencies before React can render.
  await page.goto(url, { timeout: 60000 })
  await page.locator('.chart canvas').first().waitFor({ timeout: 30000 })
  await capture('preview')
  await field('Dataset').selectOption({ label: 'DEMO · 1d · Fictional' })
  await field('Short Window').fill('2')
  await field('Long Window').fill('3')
  await field('Initial capital').fill('1000')
  await field('Benchmark').selectOption('buy_and_hold')
  await page.getByText('Position sizing & risk', { exact: true }).click()
  await field('Size by').selectOption('risk')
  await field('Per asset (%)').fill('25')
  await field('Drawdown cap (%)').fill('15')
  await page.getByText('Position sizing & risk', { exact: true }).click()
  await button('Run backtest').click()
  await page.locator('.stats').getByText('949.90', { exact: true }).waitFor()
  await page.locator('.chart canvas').first().waitFor()
  assert.equal(await page.getByText(/Draft changed/).count(), 0)
  await wait(500)
  await capture('results')
  await button('Candles').click()
  await page.locator('[aria-label="Price chart"] canvas').first().waitFor()
  const [file] = await Promise.all([page.waitForEvent('download'), button('Report JSON').click()])
  const report = JSON.parse(await readFile(await file.path(), 'utf8'))
  assert.equal(report.run.config.execution.commission_rate, 0.001)
  assert.equal(report.run.completed, 8)
  assert.equal(report.result.fills[0].timestamp, '2025-01-05T00:00:00Z')
  assert.ok(Math.abs(report.result.metrics.final_equity - 949.9000999000999) < 1e-8)
  console.log(
    'Report verified',
    report.result.metrics.final_equity,
    report.result.metrics.total_return,
  )
  const [html] = await Promise.all([page.waitForEvent('download'), button('HTML report').click()])
  const documentText = await readFile(await html.path(), 'utf8')
  assert.ok(
    documentText.includes('949.90') &&
      documentText.includes('<polyline') &&
      documentText.includes(report.run.strategy_version),
  )
  assert.ok(report.result.equity.some((m) => m.units.DEMO > 0))
  const [draft] = await Promise.all([page.waitForEvent('download'), button('Export').click()])
  const config = JSON.parse(await readFile(await draft.path(), 'utf8'))
  if (process.env.QE_SCREENSHOTS) {
    await draft.saveAs('dist/config.json')
    await html.saveAs('dist/report.html')
    await file.saveAs('dist/report.json')
  }
  assert.deepEqual(config, report.run.config)
  await button('Reset configuration').click()
  await field('Strategy').selectOption('buy_and_hold')
  assert.equal(await field('Short Window').count(), 0)
  const [chooser] = await Promise.all([page.waitForEvent('filechooser'), button('Import').click()])
  await chooser.setFiles({
    name: 'research.json',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(config)),
  })
  await field('Short Window').waitFor()
  await button('Run backtest').click()
  await page.locator('.stats').getByText('949.90', { exact: true }).waitFor()
  const [repeated] = await Promise.all([
    page.waitForEvent('download'),
    button('Report JSON').click(),
  ])
  const replay = JSON.parse(await readFile(await repeated.path(), 'utf8'))
  assert.notEqual(replay.run.id, report.run.id)
  assert.deepEqual(replay.result, report.result)
  console.log('Export, import and replay verified')
  await button('Run history').click()
  await button('Open run').first().click()
  await page.locator('.stats').getByText('949.90', { exact: true }).waitFor()
  await page.setViewportSize({ width: 390, height: 844 })
  await wait(250)
  await capture('mobile')
  assert.ok(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    'Mobile overflow',
  )
  await button('Market data').click()
  await field('Symbol').fill('TEST')
  await field('OHLCV file').setInputFiles('../examples/sample_prices.csv')
  await button('Add dataset').click()
  await page.getByText(/Loaded 8 validated/).waitFor()
  await button('Use dataset').click()
  await button('Run backtest').waitFor()
  await page.setViewportSize({ width: 1440, height: 970 })
  await button('Optimization').click()
  await button('Optimize').click()
  await page.getByText('In-sample rankings', { exact: true }).waitFor({ timeout: 30000 })
  assert.equal(await button('Use in backtest').count(), 9)
  await capture('optimization')
  await button('Use in backtest').first().click()
  assert.ok(['3', '5', '8'].includes(await field('Short Window').inputValue()))
  console.log('Optimization and draft replay verified')
  await button('Validation').click()
  await button('Validate').click()
  await page.getByText('Out-of-sample results', { exact: true }).waitFor({ timeout: 30000 })
  await page.getByText('Cost sensitivity', { exact: true }).waitFor()
  await capture('validation')
  console.log('Walk-forward results verified')
  await button('Comparison').click()
  const choices = page.getByRole('checkbox')
  await choices.nth(0).check()
  await choices.nth(1).check()
  await page.getByRole('img', { name: 'Combined equity' }).waitFor()
  await page.getByRole('img', { name: 'Combined drawdowns' }).waitFor()
  await capture('comparison')
  await page.setViewportSize({ width: 390, height: 844 })
  assert.ok(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    'Comparison overflow',
  )
  console.log('HTML, holdings and comparison verified')

  // Reuse the hand-calculated Python ledger, starting from actual CSV uploads.
  await page.setViewportSize({ width: 1440, height: 970 })
  await button('Market data').click()
  for (const [symbol, file, count] of [
    ['B', 'open_holding.csv', 2],
    ['A', 'stop_gap.csv', 3],
  ]) {
    await field('Symbol').fill(symbol)
    await field('OHLCV file').setInputFiles('../tests/fixtures/' + file)
    await button('Add dataset').click()
    await page.getByText(`Loaded ${count} validated bars for ${symbol}.`).waitFor()
  }
  await button('Use dataset').click()
  await button('Add asset').click()
  const additional = page.getByRole('combobox', { name: 'Additional asset' })
  const holding = await additional
    .locator('option')
    .filter({ hasText: /^B ·/ })
    .getAttribute('value')
  assert.ok(holding)
  await additional.selectOption(holding)
  await field('Strategy').selectOption('buy_and_hold')
  await field('Initial capital').fill('1000')
  await field('Commission (%)').fill('0')
  await page.getByText('Position sizing & risk', { exact: true }).click()
  await field('Size by').selectOption('fixed')
  await field('Fixed units').fill('2')
  await field('Stop loss (%)').fill('10')
  await page.getByText('Execution costs', { exact: true }).click()
  await field('Fixed fee').fill('1')
  await field('Slip per unit').fill('0.5')
  await button('Run backtest').click()
  await page.locator('.stats').getByText('990.00', { exact: true }).waitFor()
  await page.getByText(/1 snapshot used stale marks/).waitFor()
  await field('Filter fills').fill('sell')
  const [sale] = await Promise.all([page.waitForEvent('download'), button('CSV').click()])
  const rows = (await readFile(await sale.path(), 'utf8')).trim().split(/\r?\n/)
  assert.equal(rows.length, 2)
  const values = JSON.parse('[' + rows[1] + ']')
  const fill = Object.fromEntries(rows[0].split(',').map((key, i) => [key, values[i]]))
  assert.equal(fill.timestamp, '2025-01-03T00:00:00Z')
  assert.equal(fill.symbol, 'A')
  assert.equal(fill.side, 'sell')
  assert.deepEqual(
    [fill.quantity, fill.base_price, fill.price, fill.fee].map(Number),
    [2, 6, 5.5, 1],
  )
  const [full] = await Promise.all([page.waitForEvent('download'), button('Report JSON').click()])
  const { result } = JSON.parse(await readFile(await full.path(), 'utf8'))
  assert.equal(result.fills.length, 3)
  assert.deepEqual(
    result.equity.map((m) => m.equity),
    [1000, 996, 990],
  )
  assert.deepEqual(result.equity.at(-1).stale_marks, ['B'])
  assert.deepEqual(result.metrics.trades.asset_pnl, { A: -12, B: 2 })
  assert.equal(result.metrics.trades.total_transaction_costs, 6)
  console.log('Two-asset ledger, filtered fills CSV and complete report verified')
  assert.equal(errors.length, 0)
  console.log('Browser smoke passed')
} catch (error) {
  if (page) console.error((await page.locator('body').innerText()).slice(0, 1800))
  throw error
} finally {
  await browser?.close()
  vite?.kill()
  service?.kill()
}
