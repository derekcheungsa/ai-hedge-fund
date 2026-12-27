"""Grade calls against SPY and against each agent's stand-in.

- Bullish is right when the stock beats SPY over six months, bearish when it trails.
- Neutral is judged only on its "wrong if".
- One and three months are early looks and do not count towards an agent's record.
- An agent earns extra say only by beating its stand-in on enough calls (see record()).
"""

from dataclasses import dataclass
from datetime import date

import pandas as pd

from src.scorecard.calls import Call, Verdict

MARKET = "SPY"
# A simple fund to hold instead of listening to the agent. Unlisted agents are compared with SPY.
# Stanley's was to be the four macro lights, but they failed their own test (docs/macro_backtest_results.md).
STAND_INS = {"Warren": "SPHQ", "Peter": "SPGP"}

HORIZONS = (1, 3, 6)  # months
OFFICIAL = 6
MIN_CALLS = 30
MIN_MONTHS = 12
MIN_STANDARD_ERRORS = 2


def stand_in(agent: str) -> str:
    return STAND_INS.get(agent, MARKET)


def due(call: Call, months: int) -> date:
    return (pd.Timestamp(call.price_date) + pd.DateOffset(months=months)).date()


@dataclass(frozen=True)
class Grade:
    months: int
    stock: float
    ahead_of_market: float  # stock minus SPY
    edge_on_market: float  # the same, with the sign flipped for a bearish call
    edge_on_stand_in: float

    @property
    def right(self) -> bool:
        return self.edge_on_market > 0


def _total_return(prices: dict[str, pd.Series], ticker: str, start: date, end: date) -> float | None:
    """Dividend-adjusted return, or None until prices reach the end date."""
    series = prices.get(ticker)
    first, last = pd.Timestamp(start), pd.Timestamp(end)
    if series is None or series.index[-1] < last:
        return None
    if first not in series.index:
        raise ValueError(f"{ticker} has no price on {start}")
    # A date with no trading uses the last close before it.
    return series.asof(last) / series[first] - 1


def grade(call: Call, prices: dict[str, pd.Series], months: int) -> Grade | None:
    """The result over one horizon, or None if it is not due, lacks prices, or the view is neutral."""
    if call.view == "Neutral":
        return None
    end = due(call, months)
    stock, market, simple = (_total_return(prices, t, call.price_date, end) for t in (call.ticker, MARKET, stand_in(call.agent)))
    if stock is None or market is None or simple is None:
        return None
    side = 1 if call.view == "Bullish" else -1
    return Grade(months, stock, stock - market, side * (stock - market), side * (stock - simple))


@dataclass(frozen=True)
class Record:
    agent: str
    stand_in: str
    calls: int
    graded: int
    right: int
    average_edge: float | None  # over the stand-in
    wrong_if_happened: int
    wrong_if_decided: int
    say: str


def record(agent: str, calls: list[Call], verdicts: dict[str, Verdict], prices: dict[str, pd.Series]) -> Record:
    """An agent's track record, and whether it has earned extra say.

    Calls logged in the same month tend to win or lose together, so each month counts as one
    observation. Six-month windows still overlap, which makes the test somewhat generous.
    """
    own = [c for c in calls if c.agent == agent]
    graded = [(c, g) for c in own if (g := grade(c, prices, OFFICIAL))]
    edges = pd.Series([g.edge_on_stand_in for _, g in graded], dtype=float)
    monthly = edges.groupby([f"{c.price_date:%Y-%m}" for c, _ in graded]).mean() if graded else edges

    if len(graded) < MIN_CALLS or len(monthly) < MIN_MONTHS:
        say = "Equal: too early"
    elif monthly.mean() > MIN_STANDARD_ERRORS * monthly.sem():
        say = "Earned extra"
    else:
        say = "Equal: no proven edge"

    decided = [verdicts[c.id] for c in own if c.id in verdicts]
    return Record(
        agent=agent,
        stand_in=stand_in(agent),
        calls=len(own),
        graded=len(graded),
        right=sum(g.right for _, g in graded),
        average_edge=edges.mean() if graded else None,
        wrong_if_happened=sum(v.happened for v in decided),
        wrong_if_decided=len(decided),
        say=say,
    )


def tickers_needed(calls: list[Call]) -> list[str]:
    needed = {MARKET} | {c.ticker for c in calls if c.view != "Neutral"} | {stand_in(c.agent) for c in calls}
    return sorted(needed)
