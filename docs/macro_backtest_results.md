# Macro reading: results

Run 27 December 2026, using the rules in [macro_backtest_plan.md](macro_backtest_plan.md) as committed
before the test. 280 month-end readings, August 2003 to November 2026.

**Result: fail. The lights should not control position size.**

## Test 1: sizing SPY (final check, January 2016 to December 2026, 0.05% cost)

| | Yearly return | Worst drop | Average in SPY |
|---|---|---|---|
| Holding SPY | 14.32% | -33.7% | 100% |
| A. Full switch | 8.85% | -13.5% | 50% |
| Fixed mix matching A | 8.56% | -17.6% | 50% |
| B. Gentle | 11.77% | -19.4% | 75% |
| Fixed mix matching B | 11.50% | -25.8% | 75% |

Both versions trail SPY by a wide margin. Each beats its fixed mix by about 0.3 points a year, and at
0.20% cost that edge disappears for A (8.37% against 8.55%) and nearly disappears for B (11.51% against 11.48%).
Worst drops were smaller than the fixed mix in the final check, but close to it in the development period.

## Test 2: next month's SPY return over cash

| Period | After good readings | After bad readings | p-value |
|---|---|---|---|
| Development | 1.10% | 0.94% | 0.87 |
| Final check | 1.38% | 1.19% | 0.86 |

No detectable difference.

## Test 3: investing styles, good minus bad readings, next month's return over SPY

| Style | Development | p | Final check | p |
|---|---|---|---|---|
| Quality (SPHQ) | 0.10% | 0.85 | 0.11% | 0.76 |
| Growth (IWF) | -0.09% | 0.59 | -0.11% | 0.78 |
| Value (IWD) | 0.25% | 0.12 | 0.19% | 0.66 |

None pass (needed below 0.017). As the plan says, the idea that macro shows which agent to trust is dropped.

## Exploratory, not part of the pass mark

The Fed funds rate wobbles by a few hundredths with no Fed move, which can switch the Fed light off.
Requiring a rise of more than 0.10 lifted the final check to 10.14% (A) and 12.41% (B). Both still fail
against SPY, and no test 2 or 3 gap became significant.

## What this does and does not show

- It covers these four lights, monthly, on SPY and three style funds. It does not test Druckenmiller's own
  judgement, or macro bets on currencies, bonds or commodities.
- Small effects could go undetected with this few months.
- Copper is Yahoo's continuous front-month future, so contract rolls add some noise.

## Rerun

`python -m src.macro.backtest DATA_DIR`, with the CSVs listed in that file. The price data is not committed.
