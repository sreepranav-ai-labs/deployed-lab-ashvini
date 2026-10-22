"""Phase 1: draft the discharge summary for one admission (Chapters 10, 11 and 13).

The model reads the stay's notes (instructions removed, no patient identifiers) and reports medicine
decisions and critical results, each with the words that show it and the note they come from. Code maps
brand names to generic names, reconciles every decision with the pharmacy chart, keeps only statements with
a source, writes the draft, and lists for the doctor everything the chart and the notes disagree on.
The doctor reviews and signs; the draft is never final.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from deployed_kit import Gateway, Tracer

from ..checks import checked, draft, reconcile, shown_notes, unsupported
from .prompts import SYSTEM, USER


@dataclass
class Result:
    admission_id: str
    discrepancies: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    events: list = field(default_factory=list)
    draft: dict = field(default_factory=dict)
    unsupported: list = field(default_factory=list)
    removed_instructions: list = field(default_factory=list)
    model_output: dict = field(default_factory=dict)
    flags: list = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0
    cost: float = 0.0


def as_dict(r: Result) -> dict:
    return asdict(r)


def read_notes(notes: str, gateway: Gateway) -> tuple[dict, list[str], dict]:
    flags, output, completions = [], None, []
    for attempt in range(2):
        retry = "" if attempt == 0 else "\n\nYour last reply was not valid JSON. Reply with the JSON object only."
        c = gateway.complete([{"role": "system", "content": SYSTEM},
                              {"role": "user", "content": USER.format(notes=notes) + retry}], json_mode=True)
        completions.append(c)
        try:
            candidate = c.json()
            if isinstance(candidate, dict):
                output = candidate
                break
        except (ValueError, json.JSONDecodeError):
            pass
        flags.append("malformed_output")
    if output is None:
        flags.append("invalid_output")
        output = {}
    usage = dict(tokens_in=sum(c.tokens_in for c in completions), tokens_out=sum(c.tokens_out for c in completions),
                 latency_ms=sum(c.latency_ms for c in completions), cost=sum(c.cost for c in completions))
    return output, flags, usage


def process(item: dict, gateway: Gateway, tracer: Tracer) -> Result:
    adm = item["admission_id"]
    trace = tracer.new_trace()
    notes, by_id, removed = shown_notes(adm)
    with tracer.span(trace, "read_notes", admission_id=adm) as span:
        output, flags, usage = read_notes(notes, gateway)
        events, findings, more = checked(output, by_id)
        span["events"], span["findings"] = len(events), len(findings)
    with tracer.span(trace, "reconcile", admission_id=adm) as span:
        discrepancies = reconcile(adm, events)
        d = draft(adm, events, findings, discrepancies)
        bad = unsupported(d, by_id)
        span["discrepancies"] = [x["medicine"] for x in discrepancies]
    if "invalid_output" in flags:
        d["for_the_doctor"].insert(0, "The notes could not be read automatically: check every medicine decision by hand.")
    return Result(adm, discrepancies, findings, events, d, bad, removed, output, flags + more, **usage)
