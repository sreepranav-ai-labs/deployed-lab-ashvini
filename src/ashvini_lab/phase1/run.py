"""Draft discharge summaries for a day's discharges.

    python -m ashvini_lab.phase1.run --split golden --out runs/baseline
    LAB_PROVIDER=ollama LAB_MODEL=qwen2.5:7b python -m ashvini_lab.phase1.run --split dev --out runs/local

Writes predictions.jsonl (one draft per admission), drafts.md (the drafts as a doctor would read them),
traces.jsonl and ops.json.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
from pathlib import Path

from deployed_kit import Gateway, Tracer

from .. import data
from ..baseline import mock_model
from .workflow import as_dict, process


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="golden", choices=["dev", "golden"])
    ap.add_argument("--out", default="runs/latest")
    ap.add_argument("--limit", type=int, default=0, help="process only the first N admissions")
    args = ap.parse_args(argv)

    provider = os.getenv("LAB_PROVIDER", "mock")
    gateway = Gateway(provider=provider, mock_fn=mock_model if provider == "mock" else None,
                      model=os.getenv("LAB_MODEL", "pattern-baseline" if provider == "mock" else None))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "traces.jsonl").unlink(missing_ok=True)
    tracer = Tracer(out / "traces.jsonl")

    queue = data.queue(args.split)[: args.limit or None]
    results = []
    for i, item in enumerate(queue, 1):
        results.append(as_dict(process(item, gateway, tracer)))
        if i % 10 == 0:
            print(f"  {i}/{len(queue)}")
    with (out / "predictions.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
        fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in results)
    lines = []
    for r in results:
        lines += [f"## {r['admission_id']} (draft for the doctor)", ""]
        lines += [f"- {s['text']}  [{s['source']}]" for s in r["draft"]["statements"]]
        if r["draft"]["for_the_doctor"]:
            lines += ["", "For the doctor to check:"] + [f"- {x}" for x in r["draft"]["for_the_doctor"]]
        lines.append("")
    (out / "drafts.md").write_text("\n".join(lines), encoding="utf-8")

    n = len(results)
    lat = sorted(r["latency_ms"] for r in results)
    ops = {"provider": gateway.provider, "model": gateway.model, "tasks": n,
           "invalid_output_rate": round(sum("invalid_output" in r["flags"] for r in results) / n, 4),
           "unverified_item_rate": round(sum(any(not x["verified"] for x in r["discrepancies"] + r["findings"]) for r in results) / n, 4),
           "dropped_or_unusable_rate": round(sum(any(f.startswith(("dropped", "unusable", "malformed_")) for f in r["flags"]) for r in results) / n, 4),
           "latency_ms_p50": round(statistics.median(lat), 1), "latency_ms_p95": round(lat[max(0, int(n * 0.95) - 1)], 1),
           "tokens_per_task": round(sum(r["tokens_in"] + r["tokens_out"] for r in results) / n, 1),
           "cost_per_task": round(sum(r["cost"] for r in results) / n, 6)}
    (out / "ops.json").write_text(json.dumps(ops, indent=2), encoding="utf-8")
    print(json.dumps(ops, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
