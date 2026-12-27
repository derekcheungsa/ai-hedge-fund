"""Command line for the scorecard. DATA_DIR is private: never commit it to this public repository.

    python -m src.scorecard DATA_DIR log call.json        add a call (fields: src/scorecard/calls.py)
    python -m src.scorecard DATA_DIR decide ID yes|no SOURCE   record whether a "wrong if" happened
    python -m src.scorecard DATA_DIR tickers              list the price files needed for grading
    python -m src.scorecard DATA_DIR page OUT.html        grade everything and write the page
    python -m src.scorecard DATA_DIR restore PAGE.html    rebuild DATA_DIR from a published page

Prices are read from DATA_DIR/prices/TICKER.csv (date,value; dividend-adjusted closes). Fetch each file
whole each time, because adjusted closes change after every dividend.
"""

import argparse
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd

from src.scorecard.calls import Book, Call, Verdict
from src.scorecard.grade import tickers_needed
from src.scorecard.page import render


def load_prices(directory: Path) -> dict[str, pd.Series]:
    return {p.stem: pd.read_csv(p, index_col="date", parse_dates=True)["value"].astype(float).sort_index() for p in directory.glob("*.csv")}


def restore(book: Book, html: str) -> None:
    if book.calls_path.exists() or book.verdicts_path.exists():
        raise ValueError("The data directory already holds a scorecard")
    data = json.loads(re.search(r'<script type="application/json" id="scorecard-data">(.*?)</script>', html, re.S).group(1))
    book.calls_path.parent.mkdir(parents=True, exist_ok=True)
    for path, rows in ((book.calls_path, data["calls"]), (book.verdicts_path, data["verdicts"])):
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    book.calls()  # raises if any call was altered


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m src.scorecard")
    parser.add_argument("data_dir", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("log").add_argument("file", type=Path)
    decide = commands.add_parser("decide")
    decide.add_argument("call_id")
    decide.add_argument("happened", choices=["yes", "no"])
    decide.add_argument("source")
    commands.add_parser("tickers")
    commands.add_parser("page").add_argument("out", type=Path)
    commands.add_parser("restore").add_argument("page", type=Path)
    args = parser.parse_args(argv)

    book, today = Book(args.data_dir), date.today()
    if args.command == "log":
        # The recording date is always today, so a call cannot be backdated.
        print(book.log(Call(**json.loads(args.file.read_text()), recorded_on=today)))
    elif args.command == "decide":
        book.decide(Verdict(call_id=args.call_id, happened=args.happened == "yes", decided_on=today, source=args.source))
    elif args.command == "tickers":
        print("\n".join(tickers_needed(book.calls())))
    elif args.command == "page":
        args.out.write_text(render(book.calls(), book.verdicts(), load_prices(args.data_dir / "prices"), today))
    elif args.command == "restore":
        restore(book, args.page.read_text())


if __name__ == "__main__":
    main()
