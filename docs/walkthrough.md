# Follow a signal through QuantEngine

Start with [the DEMO experiment](dashboard-walkthrough.md). The fourth close is 20 after three closes at 10. The two-bar SMA is (10 + 20) / 2 = 15. The three-bar SMA is (10 + 10 + 20) / 3 = 13.33. The fast average is higher. Only after this close can the strategy request entry. The next open is 20. The identical price hides a one-bar timing difference, so test the timestamp too.

| Component | What to explain at the keyboard |
| --- | --- |
| Market data | Providers normalize OHLCV. Reject invalid prices and timestamps. Flag gaps, retain adjustment metadata and fingerprint snapshots. Identical symbols can refer to different histories. |
| Mathematics | A simple return is current value divided by prior value minus one. Compound growth factors. A 10% gain and 10% loss turn 100 into 99. |
| Indicators | Rolling windows use only available history. A missing warm-up value cannot be interpreted as a zero measurement. |
| Strategies | Registry metadata defines parameters. A strategy chooses a target. The portfolio decides what it can afford. |
| Simulation | The vectorized path shifts targets to later opens. The event path processes updates in order. Compare equivalent timing, sizing and costs before comparing results. |
| Execution | A fill records quantity, base price, adverse adjustments and commission. A stop triggered at the close can gap beyond its threshold. Prior volume is only a participation proxy. |
| Portfolio | Equity equals cash plus the sum of units times marks. In the [two-asset example](testing.md), cash 946 plus two B units at 22 equals 990. Realized loss 12 plus unrealized gain 2 reconciles to a loss of 10. Costs are already included. |
| Risk | The DEMO risk budget is 1% of 1,000, or 10. A 10% stop on 20 risks 2 per unit, suggesting five units before costs. With 0.1% commission the request is 10 / (20 x 1.001 x 0.10), about 4.995 units. A gap can lose more. |
| Analytics | Divide equity by its running peak and subtract one. A fall from 120 to 90 is a 25% drawdown. Explain observation frequency, benchmark and the zero-variance case before quoting Sharpe. |
| API | FastAPI validates requests, resolves data IDs and returns HTTP 202. A lock protects job records while a worker simulates. Acceptance does not guarantee success. |
| React | Distinguish the editable draft from the completed run. TanStack Query polls the run ID. Charts and exports use the resolved run. A 0.1% input becomes 0.001 exactly once. |
| Optimization | A bounded grid evaluates combinations. A seeded search samples candidates reproducibly. Compare neighboring scores to spot fragile winners. |
| Validation | Fit on earlier observations, freeze the choice and evaluate later windows. Block bootstrap samples preserve some local dependence. Cost stress asks whether turnover consumes the apparent advantage. |
| Portfolio research | Compare dated returns on matched observations. Inspect concentrations, shared cash and stale marks before interpreting correlation or diversification. |
| Performance | Copying every history prefix has quadratic total cost. Extracting the last w values costs O(nw) for n decisions. Check parity before timing. Separate cold compilation and process startup from steady-state execution. |
| Testing | A hand ledger catches shared mistakes. Unit tests check formulas, mocked providers check boundaries, API tests check transport and Chrome checks actual downloads. See the [test map](testing.md). |
| Distribution | A Dockerfile builds an image with code and dependencies. A container runs that image with its own filesystem and network context. Compose connects services by name. A volume persists files independently of a container. This API stores runs in RAM, so export them. |

## How a change reaches a release

A push or pull request triggers the [workflow](../.github/workflows/ci.yml). Each job gets a separate Linux runner. Steps inside a job share its checkout. Python constraints and the npm lockfile guide installation. Caches save downloads. A cache hit cannot replace installation or tests.

The Python job checks dependencies, lint, tests and packaging. The frontend job checks components, types and bundling. Compose builds both images, waits for the backend health probe, then runs the browser script against the published loopback ports. The script fails if the ledger, exports or replay disagree. Cleanup runs even after failure. No job deploys a service.

A commit identifies the source. An annotated tag gives that commit a version name. A GitHub Release adds notes and optional downloads. Under semantic versioning, 1.0.1 fixes a compatible bug, 1.1.0 adds a compatible feature and 2.0.0 signals a breaking public contract change. Preserve old run inputs and engine versions because even a corrected bug can change an old result.

## Interview practice

- **Quantitative finance** — Why check the timestamp when the next open equals the signal close? How would a gap affect stop-based sizing? What makes a Sharpe ratio undefined?
- **Python** — When would a generator save memory? Why can a spawned worker be slower than a loop? How do you prove that a wheel imports away from the checkout?
- **Backend** — What can race when cancellation and completion coincide? Why return 202? What would happen to in-memory IDs if you started multiple API workers?
- **Architecture** — Why keep the execution model out of React? What belongs in a configuration versus a full report? Why can a browser reach localhost but fail to resolve the Compose service name?
- **Research** — How can selecting windows on the holdout leak information? Why resample blocks? What can stale marks do to measured volatility?
- **Performance** — How would you distinguish a faster algorithm from a warm cache? Which allocations does parent-process tracing miss? Why retain a simple reference implementation?

**Exercise.** Set fixed fees to zero in the two-asset fixture. Predict cash, equity and both P&L contributions before replaying. Three fills each save one dollar. Cash should be 949, marked holdings 44 and equity 993. A contributes -10 and B contributes +3.
