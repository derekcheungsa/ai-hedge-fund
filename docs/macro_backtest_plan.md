# Macro reading: rules and pass mark

Result: failed. See [macro_backtest_results.md](macro_backtest_results.md). The rules below are unchanged since before the test.

Written before any price history was loaded. Do not edit the rules to fit the results;
record later variants separately and label them as exploratory.

## The four lights

Each light is on ("for") or off ("against"). The signals and look-back windows come from the
Druckenmiller call log; the log does not state its exact cut-offs, so zero is used throughout.

| Light | Measure | On when |
|---|---|---|
| Fed | Fed funds rate, change over 6 months | change <= 0 |
| Credit | BAA spread over the 10-year Treasury, change over 3 months | change <= 0 |
| Copper | Copper future, change over 3 months | change > 0 |
| Breadth | Equal-weight S&P 500 (RSP) minus SPY, 3-month total return | difference > 0 |

## Exposure

| Lights on | In SPY | In cash |
|---|---|---|
| 0-1 | 0% | 100% |
| 2 | 50% | 50% |
| 3-4 | 100% | 0% |

The log calls one light in four "not playing", which fixes the first row. The other rows are a choice.

## Timing

- Read the lights after the close on the last trading day of each month.
- FRED series are lagged by one extra business day, because they are published the next day.
- Trade at the close of the following trading day.
- Cash earns the Fed funds rate. SPY returns include dividends.
- Cost: 0.05% of the amount traded. Also reported at 0.10% and 0.20%.

## Periods

- Development: first month with all four lights, to December 2015.
- Final check: January 2016 onward. Looked at once, with the rules above.

## Pass mark (final check period, after costs)

1. Higher yearly return than holding SPY.
2. Higher yearly return than a fixed SPY/cash mix with the same average exposure. This separates
   timing skill from simply holding less stock.

Both must hold for the lights to control position size. Lower drawdown alone is reported, not a pass.

## Known limits

- The lights were picked by someone who already knew this history, so even the final check is
  not truly unseen.
- RSP began in 2003, so the full test covers few recessions.

# Elevated version (added before any test was run)

Macro sets the size of bets and never vetoes another agent. Every agent is graded against a simple
stand-in for its style, and gains influence only by beating it. Until there are enough graded calls,
all agents count equally.

| Agent | Stand-in |
|---|---|
| Warren | Quality ETF (SPHQ) |
| Peter | Growth at a reasonable price ETF (to be chosen) |
| Stanley | The plain four-light rule |
| Bill, Howard | SPY, until something closer is found |

## Test 1: does macro help set size?

Two versions, both judged by the pass mark above.

| Lights on | A. Full switch, in SPY | B. Gentle, in SPY |
|---|---|---|
| 0-1 | 0% | 50% |
| 2 | 50% | 75% |
| 3-4 | 100% | 100% |

## Test 2: do the lights say anything about next month?

Compare SPY's return over cash in the month after good readings (3-4 lights) and bad readings (0-1).

## Test 3: do investing styles behave differently?

- Styles: quality (SPHQ, from December 2005), growth (IWF), value (IWD).
- Measure: the style's return minus SPY's, over the month after each reading, good against bad.
- Pass for a style: two-sided permutation p-value below 0.05 / 3, and the same direction in the
  development and final check periods.
- If no style passes, drop the idea that macro shows which agent to trust. Keep the scorecard and stand-ins.
- SPHQ changed its index over the years, so it is an imperfect record of "quality".
