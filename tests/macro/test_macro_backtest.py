import numpy as np
import pandas as pd
import pytest

from src.macro.backtest import cash_returns, good_minus_bad, holding_returns, simulate, summary, trade_dates
from src.macro.lights import month_end_sessions, read_lights

SESSIONS = pd.bdate_range("2020-01-01", "2021-03-10")


def ramp(start, end):
    return pd.Series(np.linspace(start, end, len(SESSIONS)), index=SESSIONS)


def lights(**overrides):
    inputs = {"spy": ramp(100, 110), "rsp": ramp(100, 130), "copper": ramp(3, 4), "fed_funds": ramp(2, 1), "spread": ramp(3, 2)}
    return read_lights(**(inputs | overrides))


def test_all_lights_on_and_off():
    assert (lights()["count"] == 4).all()
    off = lights(rsp=ramp(100, 90), copper=ramp(4, 3), fed_funds=ramp(1, 2), spread=ramp(2, 3))
    assert (off["count"] == 0).all()


def test_unchanged_fed_and_spread_count_as_on_but_flat_copper_does_not():
    flat = lights(fed_funds=ramp(1, 1), spread=ramp(2, 2), copper=ramp(3, 3))
    assert flat["fed"].all() and flat["credit"].all() and not flat["copper"].any()


def test_needs_six_months_of_history_and_skips_the_unfinished_month():
    index = lights().index
    assert index[0] == pd.Timestamp("2020-07-31")
    assert index[-1] == pd.Timestamp("2021-02-26")
    assert month_end_sessions(SESSIONS)[-1] == pd.Timestamp("2021-02-26")


def test_readings_ignore_later_data():
    day = pd.Timestamp("2020-10-30")
    base = lights().loc[day]
    changed = {}
    for name in ("spy", "rsp", "copper", "fed_funds", "spread"):
        series = {"spy": ramp(100, 110), "rsp": ramp(100, 130), "copper": ramp(3, 4), "fed_funds": ramp(2, 1), "spread": ramp(3, 2)}[name]
        # FRED values for the reading day itself are not yet published, so they must not matter either.
        cutoff = series.index >= day if name in ("fed_funds", "spread") else series.index > day
        changed[name] = series.where(~cutoff, 999.0)
    pd.testing.assert_series_equal(lights(**changed).loc[day], base)


def test_trades_happen_the_session_after_the_reading():
    assert trade_dates(pd.DatetimeIndex(["2020-07-31"]), SESSIONS)[0] == pd.Timestamp("2020-08-03")


def test_new_weight_earns_only_from_the_day_after_the_trade_and_pays_cost():
    days = pd.bdate_range("2020-01-01", periods=4)
    price = pd.Series([100.0, 110.0, 121.0, 133.1], index=days)
    cash = pd.Series(0.0, index=days)
    result = simulate(pd.Series([0.0, 1.0], index=days[[0, 2]]), price, cash, cost=0.01)
    assert result["return"].tolist() == pytest.approx([0.0, -0.01, 0.10])


def test_weights_drift_between_trades():
    days = pd.bdate_range("2020-01-01", periods=3)
    price = pd.Series([100.0, 200.0, 200.0], index=days)
    result = simulate(pd.Series([0.5], index=days[:1]), price, pd.Series(0.0, index=days), cost=0.0)
    assert result["weight"].tolist() == pytest.approx([0.5, 2 / 3])


def test_fully_invested_matches_holding():
    spy = ramp(100, 150)
    targets = pd.Series(1.0, index=SESSIONS[::20])
    result = simulate(targets, spy, pd.Series(0.0, index=SESSIONS), cost=0.01)
    assert (1 + result["return"]).prod() == pytest.approx(1.5)


def test_cash_uses_the_earlier_rate_and_counts_weekends():
    days = pd.DatetimeIndex(["2020-01-03", "2020-01-06"])
    assert cash_returns(pd.Series([3.6, 99.0], index=days), days).iloc[1] == pytest.approx(0.036 * 3 / 360)


def test_drawdown_includes_a_loss_on_the_first_day():
    assert summary(pd.Series([-0.5, 0.1]))["drawdown"] == pytest.approx(-0.5)


def test_holding_returns_run_from_trade_to_trade():
    readings = month_end_sessions(SESSIONS)[:3]
    trades = trade_dates(readings, SESSIONS)
    spy = ramp(100, 150)
    result = holding_returns(spy, trades, readings)
    assert len(result) == 2
    assert result.iloc[0] == pytest.approx(spy[trades[1]] / spy[trades[0]] - 1)


def test_permutation_finds_a_real_gap_and_not_a_missing_one():
    index = pd.RangeIndex(60)
    count = pd.Series([4, 0] * 30, index=index)
    noise = pd.Series(np.random.default_rng(1).normal(size=60), index=index)
    assert good_minus_bad(noise + (count == 4) * 5, count, draws=2000)["p"] < 0.01
    assert good_minus_bad(pd.Series(np.repeat([1.0, 2.0], 30), index=index), count, draws=2000)["p"] > 0.5
