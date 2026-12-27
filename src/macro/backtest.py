"""Backtest the macro lights. Rules and pass marks: docs/macro_backtest_plan.md.

Usage: python -m src.macro.backtest DATA_DIR
DATA_DIR holds date,value CSVs: SPY, RSP, HG, IWF, IWD, SPHQ (dividend-adjusted closes), DFF, BAA10Y.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.macro.lights import read_lights

FULL_SWITCH = {0: 0.0, 1: 0.0, 2: 0.5, 3: 1.0, 4: 1.0}
GENTLE = {0: 0.5, 1: 0.5, 2: 0.75, 3: 1.0, 4: 1.0}
FINAL_CHECK_START = "2016-01-01"


def load(directory: Path, name: str) -> pd.Series:
    return pd.read_csv(directory / f"{name}.csv", index_col="date", parse_dates=True)["value"].astype(float).sort_index()


def trade_dates(readings: pd.DatetimeIndex, sessions: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The session after each reading."""
    return sessions[sessions.get_indexer(readings) + 1]


def cash_returns(fed_funds: pd.Series, sessions: pd.DatetimeIndex) -> pd.Series:
    """Interest earned between sessions, at the rate known at the start (actual/360)."""
    days = sessions.to_series().diff().dt.days
    rate = fed_funds.reindex(sessions, method="ffill").shift(1)
    return (rate / 100 * days / 360).fillna(0.0)


def simulate(targets: pd.Series, price: pd.Series, cash: pd.Series, cost: float) -> pd.DataFrame:
    """Daily returns when moved to each target weight at that session's close, drifting in between.

    The first position is free, so every strategy and benchmark starts on the same footing.
    """
    sessions = price.index[price.index >= targets.index[0]]
    stock_returns = price.pct_change()
    weight = targets.iloc[0]
    rows = []
    for day in sessions[1:]:
        held = weight
        growth = 1 + held * stock_returns[day] + (1 - held) * cash[day]
        weight = held * (1 + stock_returns[day]) / growth
        if day in targets.index:
            growth *= 1 - cost * abs(targets[day] - weight)
            weight = targets[day]
        rows.append((day, growth - 1, held))
    return pd.DataFrame(rows, columns=["date", "return", "weight"]).set_index("date")


def summary(returns: pd.Series) -> dict:
    curve = pd.concat([pd.Series([1.0]), (1 + returns).cumprod()])
    # Each return covers the time since the session before it, so day counts match calendar years closely.
    years = len(returns) / 252
    return {"yearly": curve.iloc[-1] ** (1 / years) - 1, "drawdown": (curve / curve.cummax() - 1).min()}


def compare(targets: pd.Series, spy: pd.Series, cash: pd.Series, cost: float, start: str | None, end: str | None) -> dict:
    """The rule, SPY, and a fixed mix with the rule's average exposure, over one period."""
    rule = simulate(targets, spy, cash, cost).loc[start:end]
    exposure = rule["weight"].mean()
    fixed = simulate(pd.Series(exposure, index=targets.index), spy, cash, cost).loc[start:end]
    hold = spy.pct_change().loc[rule.index]
    result = {"exposure": exposure, "rule": summary(rule["return"]), "spy": summary(hold), "fixed": summary(fixed["return"])}
    result["passed"] = result["rule"]["yearly"] > max(result["spy"]["yearly"], result["fixed"]["yearly"])
    return result


def holding_returns(price: pd.Series, trades: pd.DatetimeIndex, readings: pd.DatetimeIndex) -> pd.Series:
    """Return from each reading's trade date to the next one's. The last reading has no complete month."""
    at_trade = price.reindex(trades).to_numpy()
    return pd.Series(at_trade[1:] / at_trade[:-1] - 1, index=readings[:-1])


def good_minus_bad(values: pd.Series, count: pd.Series, draws: int = 20000, seed: int = 0) -> dict:
    """Mean after 3-4 lights minus mean after 0-1, with a two-sided permutation p-value."""
    values = values.dropna()
    count = count.reindex(values.index)
    good, bad = values[count >= 3].to_numpy(), values[count <= 1].to_numpy()
    gap = good.mean() - bad.mean()
    pooled = np.concatenate([good, bad])
    rng = np.random.default_rng(seed)
    shuffled = rng.permuted(np.tile(pooled, (draws, 1)), axis=1)
    gaps = shuffled[:, : len(good)].mean(axis=1) - shuffled[:, len(good) :].mean(axis=1)
    p = (np.sum(np.abs(gaps) >= abs(gap) - 1e-15) + 1) / (draws + 1)
    return {"good": good.mean(), "bad": bad.mean(), "gap": gap, "p": p, "n_good": len(good), "n_bad": len(bad)}


def main(directory: Path) -> None:
    spy, rsp, copper = (load(directory, n) for n in ("SPY", "RSP", "HG"))
    fed_funds, spread = load(directory, "DFF"), load(directory, "BAA10Y")
    styles = {n: load(directory, n) for n in ("SPHQ", "IWF", "IWD")}
    cash = cash_returns(fed_funds, spy.index)
    periods = {"development": (None, "2015-12-31"), "final check": (FINAL_CHECK_START, None), "full": (None, None)}

    # The dead band is exploratory: the Fed funds rate wobbles by a few hundredths without any Fed move.
    for label, band in (("AS PLANNED", 0.0), ("EXPLORATORY: Fed change must exceed 0.10 to count as a rise", 0.10)):
        lights = read_lights(spy, rsp, copper, fed_funds, spread, fed_deadband=band)
        trades = trade_dates(lights.index, spy.index)
        print(f"\n===== {label} =====")
        print(f"{len(lights)} readings, {lights.index[0].date()} to {lights.index[-1].date()}")
        print("months by lights on:", lights["count"].value_counts().sort_index().to_dict())

        for name, table in (("A full switch", FULL_SWITCH), ("B gentle", GENTLE)):
            targets = pd.Series(lights["count"].map(table).to_numpy(), index=trades)
            for period, (start, end) in periods.items():
                for cost in (0.0005, 0.001, 0.002) if period == "final check" else (0.0005,):
                    r = compare(targets, spy, cash, cost, start, end)
                    line = " | ".join(f"{k} {r[k]['yearly']:7.2%} dd {r[k]['drawdown']:7.1%}" for k in ("rule", "spy", "fixed"))
                    print(f"{name:14} {period:12} cost {cost:.2%} exposure {r['exposure']:.0%} | {line} | {'PASS' if r['passed'] else 'fail'}")

        spy_month = holding_returns(spy, trades, lights.index)
        cash_month = holding_returns((1 + cash).cumprod(), trades, lights.index)
        series = {"SPY-cash": spy_month - cash_month}
        series |= {f"{n}-SPY": holding_returns(p, trades, lights.index) - spy_month for n, p in styles.items()}
        for name, values in series.items():
            for period, (start, end) in periods.items():
                # A reading at the end of December 2015 is traded in January 2016.
                values_in = values[(trades[:-1] >= (start or "1900")) & (trades[:-1] <= (end or "2100"))]
                g = good_minus_bad(values_in, lights["count"])
                print(f"{name:9} {period:12} good {g['good']:7.2%} (n={g['n_good']}) bad {g['bad']:7.2%} (n={g['n_bad']}) gap {g['gap']:7.2%} p={g['p']:.3f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
