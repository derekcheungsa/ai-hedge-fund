"""The four macro lights defined in docs/macro_backtest_plan.md."""

import pandas as pd

LIGHTS = ["fed", "credit", "copper", "breadth"]


def month_end_sessions(sessions: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Last trading day of each complete month. A month counts as complete once a later month has begun."""
    last = pd.Series(sessions, index=sessions).groupby(sessions.to_period("M")).max()
    return pd.DatetimeIndex(last.iloc[:-1])


def _asof(series: pd.Series, dates) -> pd.Series:
    """Latest value on or before each date. Dates before the series begins give NaN."""
    return pd.Series(series.asof(pd.DatetimeIndex(dates)).to_numpy(), index=range(len(dates)))


def read_lights(spy: pd.Series, rsp: pd.Series, copper: pd.Series, fed_funds: pd.Series, spread: pd.Series, fed_deadband: float = 0.0) -> pd.DataFrame:
    """Return the four lights and their count for each month end, using only data published by then."""
    sessions = spy.index
    dates = month_end_sessions(sessions)
    # FRED publishes a day late, so the newest usable observation is from the previous session.
    fred_dates = pd.DatetimeIndex([sessions[max(sessions.get_loc(d) - 1, 0)] for d in dates])
    three, six = pd.DateOffset(months=3), pd.DateOffset(months=6)

    fed = _asof(fed_funds, fred_dates) - _asof(fed_funds, fred_dates - six)
    credit = _asof(spread, fred_dates) - _asof(spread, fred_dates - three)
    copper_change = _asof(copper, dates) / _asof(copper, dates - three) - 1
    breadth = _asof(rsp, dates) / _asof(rsp, dates - three) - _asof(spy, dates) / _asof(spy, dates - three)

    changes = pd.DataFrame({"fed": fed, "credit": credit, "copper": copper_change, "breadth": breadth})
    changes.index = dates
    changes = changes.dropna()
    # Rounding removes floating-point noise: the rates are quoted to two decimals.
    lights = pd.DataFrame(
        {
            "fed": changes["fed"].round(6) <= fed_deadband,
            "credit": changes["credit"].round(6) <= 0,
            "copper": changes["copper"] > 0,
            "breadth": changes["breadth"] > 0,
        }
    )
    lights["count"] = lights[LIGHTS].sum(axis=1)
    return lights.join(changes.add_suffix("_change"))
