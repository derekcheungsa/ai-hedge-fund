from datetime import date

import pandas as pd
import pytest

from src.scorecard.__main__ import restore
from src.scorecard.calls import Book, Call, Verdict
from src.scorecard.grade import due, grade, record, tickers_needed
from src.scorecard.page import points, render


def make(**changes):
    fields = dict(agent="Bill", ticker="AAA", name="Triple A", view="Bullish", price=100, price_date="2026-01-05", recorded_on="2026-01-06", wrong_if="Sales fall", check_by="2026-03-01")
    return Call(**(fields | changes))


def series(end_value, end="2026-07-10"):
    days = pd.bdate_range("2026-01-05", end)
    values = pd.Series(100.0, index=days)
    values.iloc[1:] = end_value
    return values


def prices(stock, market, simple=100.0):
    return {"AAA": series(stock), "SPY": series(market), "SPHQ": series(simple)}


def test_bullish_and_bearish_are_graded_against_the_market():
    assert grade(make(), prices(110, 105), 6).right
    assert not grade(make(), prices(110, 115), 6).right
    bearish = grade(make(view="Bearish"), prices(110, 115), 6)
    assert bearish.right
    assert bearish.edge_on_market == pytest.approx(0.05)
    assert bearish.ahead_of_market == pytest.approx(-0.05)


def test_edge_uses_the_agents_own_stand_in():
    result = grade(make(agent="Warren"), prices(110, 105, simple=120), 6)
    assert result.right and result.edge_on_stand_in == pytest.approx(-0.10)


def test_neutral_and_unfinished_calls_get_no_grade():
    assert grade(make(view="Neutral"), prices(110, 105), 6) is None
    early = {k: v[:"2026-07-02"] for k, v in prices(110, 105).items()}
    assert grade(make(), early, 6) is None
    assert grade(make(), early, 3) is not None


def test_weekend_due_date_uses_the_close_before_it():
    call = make()
    assert due(call, 6) == date(2026, 7, 5)  # a Sunday
    data = prices(110, 100)
    data["AAA"].loc["2026-07-06":] = 50.0
    assert grade(call, data, 6).stock == pytest.approx(0.10)


def test_missing_entry_price_is_an_error():
    data = prices(110, 105)
    data["AAA"] = data["AAA"].iloc[1:]
    with pytest.raises(ValueError, match="no price"):
        grade(make(), data, 6)


def many_calls(count, months):
    days = [pd.offsets.BDay().rollforward(pd.Timestamp(2024, 1, 2) + pd.DateOffset(months=i % months, days=i // months)) for i in range(count)]
    return [make(price_date=d.date(), recorded_on=d.date(), check_by="2027-01-01", ticker="AAA") for d in days]


def growing(rate):
    days = pd.bdate_range("2024-01-01", "2026-06-30")
    return pd.Series([(1 + rate) ** i for i in range(len(days))], index=days)


def test_extra_say_needs_enough_calls_enough_months_and_an_edge():
    winning = {"AAA": growing(0.001), "SPY": growing(0.0005)}
    losing = {"AAA": growing(0.0001), "SPY": growing(0.0005)}
    assert record("Bill", many_calls(29, 12), {}, winning).say == "Equal: too early"
    assert record("Bill", many_calls(36, 6), {}, winning).say == "Equal: too early"
    assert record("Bill", many_calls(36, 12), {}, winning).say == "Earned extra"
    assert record("Bill", many_calls(36, 12), {}, losing).say == "Equal: no proven edge"


def test_book_round_trip_and_verdicts(tmp_path):
    book = Book(tmp_path)
    call_id = book.log(make())
    book.decide(Verdict(call_id=call_id, happened=True, decided_on="2026-03-01", source="Results"))
    assert book.calls() == [make()]
    assert record("Bill", book.calls(), book.verdicts(), {}).wrong_if_happened == 1
    with pytest.raises(ValueError, match="already has a verdict"):
        book.decide(Verdict(call_id=call_id, happened=False, decided_on="2026-03-02", source="Results"))
    with pytest.raises(ValueError, match="No call"):
        book.decide(Verdict(call_id="nope", happened=False, decided_on="2026-03-02", source="Results"))


def test_book_refuses_edits_duplicates_and_backdating(tmp_path):
    book = Book(tmp_path)
    book.log(make())
    with pytest.raises(ValueError, match="already has a call"):
        book.log(make(view="Bearish"))
    with pytest.raises(ValueError, match="within 5 days"):
        book.log(make(ticker="BBB", recorded_on="2026-02-01"))
    with pytest.raises(ValueError, match="future"):
        book.log(make(ticker="BBB", check_by="2026-01-06"))
    book.calls_path.write_text(book.calls_path.read_text().replace("Bullish", "Bearish"))
    with pytest.raises(ValueError, match="changed after"):
        book.calls()


def test_tickers_needed_include_stand_ins_but_not_neutral_stocks():
    calls = [make(agent="Warren"), make(ticker="ZZZ", view="Neutral")]
    assert tickers_needed(calls) == ["AAA", "SPHQ", "SPY"]


def test_page_escapes_text_and_restores_the_book(tmp_path):
    call = make(wrong_if="</script><b>x</b>")
    book = Book(tmp_path / "a")
    book.log(call)
    html = render(book.calls(), {}, {}, date(2026, 1, 6))
    assert "</script><b>x" not in html
    assert "No final grades yet" in html
    copy = Book(tmp_path / "b")
    restore(copy, html)
    assert copy.calls() == [call]
    with pytest.raises(ValueError, match="already holds"):
        restore(copy, html)


def test_page_shows_results_and_overdue_checks():
    html = render([make()], {}, prices(110, 105), date(2026, 7, 10))
    assert "1 of 1 graded calls were right" in html
    assert "5.0 points ahead of the S&amp;P 500. <b>Right.</b>" in html
    assert "Overdue" in html


def test_points_wording():
    assert points(-0.052) == "5.2 points behind"
    assert points(0.0001) == "level with"
