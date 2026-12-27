"""Investment calls and the append-only files that hold them.

Calls are private: keep the data directory out of this public repository.
"""

import hashlib
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# A call may be logged a few days after the close it uses (weekends, holidays), but not weeks later,
# when its outcome could already be partly known.
MAX_DAYS_LATE = 5


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    agent: str = Field(min_length=1)
    ticker: str = Field(min_length=1)
    name: str
    view: Literal["Bullish", "Neutral", "Bearish"]
    confidence: float | None = Field(default=None, ge=0, le=100)
    size: str = "None"
    price: float = Field(gt=0)
    price_date: date  # the close this call was made at
    recorded_on: date
    wrong_if: str = Field(min_length=1)
    check_by: date
    notes: dict[str, str] = {}

    @property
    def id(self) -> str:
        """Fingerprint of the contents, so an edited call no longer matches the id it was stored under."""
        return hashlib.sha256(json.dumps(self.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()[:12]


class Verdict(BaseModel):
    """Whether a call's "wrong if" happened. A person or agent decides this from the named source."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    call_id: str
    happened: bool
    decided_on: date
    source: str = Field(min_length=1)


class Book:
    def __init__(self, directory: Path):
        self.calls_path = directory / "calls.jsonl"
        self.verdicts_path = directory / "verdicts.jsonl"

    def calls(self) -> list[Call]:
        found = []
        for row in _read(self.calls_path):
            stored_id = row.pop("id")
            call = Call(**row)
            if call.id != stored_id:
                raise ValueError(f"The {call.agent} call on {call.ticker} of {call.price_date} was changed after it was logged")
            found.append(call)
        return found

    def verdicts(self) -> dict[str, Verdict]:
        return {row["call_id"]: Verdict(**row) for row in _read(self.verdicts_path)}

    def log(self, call: Call) -> str:
        late = call.recorded_on - call.price_date
        if not timedelta(0) <= late <= timedelta(days=MAX_DAYS_LATE):
            raise ValueError(f"A call must be recorded within {MAX_DAYS_LATE} days after its price date")
        if call.check_by <= call.recorded_on:
            raise ValueError("check_by must be in the future")
        if any((c.agent, c.ticker, c.price_date) == (call.agent, call.ticker, call.price_date) for c in self.calls()):
            raise ValueError(f"{call.agent} already has a call on {call.ticker} at that close. Log a new view at a later close instead")
        _append(self.calls_path, {"id": call.id, **call.model_dump(mode="json")})
        return call.id

    def decide(self, verdict: Verdict) -> None:
        if verdict.call_id not in {c.id for c in self.calls()}:
            raise ValueError(f"No call has the id {verdict.call_id}")
        if verdict.call_id in self.verdicts():
            raise ValueError("This call already has a verdict")
        _append(self.verdicts_path, verdict.model_dump(mode="json"))


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(row) + "\n")
