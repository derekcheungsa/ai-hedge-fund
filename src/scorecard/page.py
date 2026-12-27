"""Render the scorecard as one HTML page. It embeds the raw calls, so the page doubles as their backup."""

import json
from datetime import date
from html import escape

import pandas as pd

from src.scorecard.calls import Call, Verdict
from src.scorecard.grade import HORIZONS, MIN_CALLS, MIN_MONTHS, due, grade, record

HEAD = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Swarm scorecard</title>
<meta name="claude:search" content="A scorecard of investment calls made by AI agents. It lists upcoming checks on a timeline, each agent's record against a simple fund, and every call with what would prove it wrong. White page with a yellow panel. Also: track record, call log, prediction tracker.">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Manrope:wght@400;600;700&display=swap">
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#101418);--ink:light-dark(#101418,#f1f3f5);--soft:light-dark(#56616c,#a9b4bf);--line:light-dark(#d5dade,#333c45);--bar:light-dark(#3f4c59,#91a0af)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Manrope,system-ui,sans-serif;overflow-x:clip}
header,section{padding:clamp(28px,4vw,56px) max(5vw,16px)}header>*,section>*{max-width:1100px;margin-inline:auto}
header{background:#ffd84a;color:#101418}h1{font-size:16px;font-weight:600;margin:0 auto 12px}
header p{font-size:clamp(32px,5vw,48px);line-height:1.08;font-weight:700;margin:0 auto;text-wrap:balance}
header small{display:block;font-size:16px;margin-top:16px}
h2{font-size:26px;line-height:1.2;margin:0 auto 20px}section+section{border-top:1px solid var(--line)}
ol{list-style:none;padding:0;margin:0 auto}ol li{display:grid;grid-template-columns:110px minmax(0,1fr);gap:4px 20px;padding:12px 0}
time{font-weight:700}i{display:block;height:10px;background:var(--bar);margin:8px 0 6px;min-width:4px}
table{width:100%;border-collapse:collapse;text-align:start}th,td{text-align:start;padding:10px 14px 10px 0;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--soft);font-weight:600;font-size:14px}
article{padding:22px 0;border-bottom:1px solid var(--line)}h3{font-size:20px;margin:0}article p{margin:6px 0;max-width:70ch}.soft{color:var(--soft)}
summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:600}summary:focus-visible{outline:3px solid var(--ink)}
ul{padding-inline-start:20px;max-width:70ch}
@media(max-width:600px){ol li{grid-template-columns:1fr}.stack thead{display:none}.stack tr{display:grid;padding-block:10px;border-bottom:1px solid var(--line)}.stack td{border:0;padding:3px 0}.stack td::before{content:attr(data-l);display:inline-block;width:9em;color:var(--soft)}}
</style></head><body>
"""


def day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def points(value: float) -> str:
    """A difference between two returns, in percentage points."""
    size = round(abs(value) * 100, 1)
    return "level with" if size == 0 else f"{size:.1f} points {'ahead of' if value > 0 else 'behind'}"


def _headline(calls: list[Call], records: list) -> str:
    count = f"{len(calls)} call{'s' if len(calls) != 1 else ''} logged"
    graded = sum(r.graded for r in records)
    if not graded:
        return f"{count}. No final grades yet."
    return f"{count}. {sum(r.right for r in records)} of {graded} graded calls were right."


def _events(calls: list[Call], verdicts: dict[str, Verdict], prices: dict[str, pd.Series], today: date) -> list[tuple[date, str]]:
    events = [(c.check_by, f"{c.name}: check whether “{c.wrong_if}”") for c in calls if c.id not in verdicts]
    for months in HORIZONS:
        waiting: dict[date, list[str]] = {}
        for c in calls:
            if c.view != "Neutral" and due(c, months) >= today and not grade(c, prices, months):
                waiting.setdefault(due(c, months), []).append(c.ticker)
        label = "Final six-month grade" if months == HORIZONS[-1] else f"Early look at {months} month{'s' if months > 1 else ''}"
        events += [(when, f"{label}: {', '.join(names)}") for when, names in waiting.items()]
    return sorted(events)


def _call(c: Call, verdicts: dict[str, Verdict], prices: dict[str, pd.Series]) -> str:
    sure = f", {c.confidence:g} out of 100 sure" if c.confidence is not None else ""
    parts = [
        f"<h3>{escape(c.name)}</h3>",
        f"<p><b>{c.view}</b>{sure}. Size: {escape(c.size.lower())}. {escape(c.agent)}, at ${c.price:,.2f} on {day(c.price_date)}.</p>",
        f"<p><b>Wrong if:</b> {escape(c.wrong_if)}</p>",
    ]
    if verdict := verdicts.get(c.id):
        parts.append(f"<p><b>{'It happened' if verdict.happened else 'It did not happen'}</b>, decided {day(verdict.decided_on)}. Source: {escape(verdict.source)}</p>")
    for months in HORIZONS:
        if g := grade(c, prices, months):
            result = f" <b>{'Right' if g.right else 'Wrong'}.</b>" if months == HORIZONS[-1] else ""
            parts.append(f"<p>After {months} month{'s' if months > 1 else ''}: {points(g.ahead_of_market)} the S&amp;P 500.{result}</p>")
    if c.notes:
        rows = "".join(f"<p><b>{escape(k)}:</b> {escape(v)}</p>" for k, v in c.notes.items())
        parts.append(f"<details><summary>Reasoning and notes</summary>{rows}</details>")
    return f"<article>{''.join(parts)}</article>"


def render(calls: list[Call], verdicts: dict[str, Verdict], prices: dict[str, pd.Series], today: date) -> str:
    records = [record(a, calls, verdicts, prices) for a in sorted({c.agent for c in calls})]
    events = _events(calls, verdicts, prices, today)
    furthest = max([(when - today).days for when, _ in events] + [1])

    timeline = "".join(
        f"<li><time>{day(when)}</time><div>{'<b>Overdue.</b> ' if when < today else ''}{escape(text)}<i style='width:{max((when - today).days, 0) / furthest:.0%}'></i></div></li>"
        for when, text in events
    )
    columns = ["Agent", "Compared with", "Calls", "Final grades", "Edge over fund", "“Wrong if” hit", "Say"]
    rows = []
    for r in records:
        edge = "None yet" if r.average_edge is None else f"{r.average_edge * 100:+.1f} points"
        cells = [r.agent, r.stand_in, r.calls, f"{r.right} right of {r.graded}" if r.graded else "None yet", edge, f"{r.wrong_if_happened} of {r.wrong_if_decided}" if r.wrong_if_decided else "None checked", r.say]
        rows.append("<tr>" + "".join(f"<td data-l='{label}'>{escape(str(cell))}</td>" for label, cell in zip(columns, cells)) + "</tr>")

    # "<" is escaped so that no text in a call can close the script element.
    backup = json.dumps({"calls": [{"id": c.id, **c.model_dump(mode="json")} for c in calls], "verdicts": [v.model_dump(mode="json") for v in verdicts.values()]}).replace("<", "\\u003c")
    return f"""{HEAD}<header><h1>Swarm scorecard</h1><p>{_headline(calls, records)}</p><small>As of {day(today)}. Research, not investment advice.</small></header>
<section><h2>What gets checked next</h2><ol>{timeline or '<li>Nothing is waiting.</li>'}</ol></section>
<section><h2>Every agent has an equal say until it proves an edge</h2><table class="stack"><thead><tr>{''.join(f'<th>{c}</th>' for c in columns)}</tr></thead><tbody>{''.join(rows)}</tbody></table></section>
<section><h2>The calls</h2><div>{''.join(_call(c, verdicts, prices) for c in calls)}</div></section>
<section><h2>How grading works</h2><ul>
<li>A bullish call is right if the stock beats the S&amp;P 500 over six months, dividends included. A bearish call is right if it trails.</li>
<li>A neutral call is judged only on its “wrong if”.</li>
<li>One and three months are early looks. They don’t count.</li>
<li>To earn extra say, an agent needs at least {MIN_CALLS} final grades spread over {MIN_MONTHS} or more months, and a clear edge over the simple fund it is compared with.</li>
<li>Calls are never edited. A changed view is a new call.</li></ul></section>
<script type="application/json" id="scorecard-data">{backup}</script></body></html>
"""
