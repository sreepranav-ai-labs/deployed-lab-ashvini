"""List the admissions a run got wrong, with the notes the model read and what it reported.

    python evals/show_errors.py --run runs/local_model-dev --split dev
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ashvini_lab.checks import shown_notes  # noqa: E402


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8")]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--split", default="dev")
    args = ap.parse_args(argv)
    labels = {l["admission_id"]: l for l in load(ROOT / "data" / f"labels_{args.split}.jsonl")}
    wrong = 0
    for p in load(Path(args.run) / "predictions.jsonl"):
        l = labels[p["admission_id"]]
        truth = {(d["medicine"], d["kind"]) for d in l["discrepancies"]}
        got = {(d["medicine"], d["kind"]) for d in p["discrepancies"]}
        crit_ok = not l["critical_note"] or any(f["verified"] and f["note"] == l["critical_note"] for f in p["findings"])
        if truth == got and crit_ok:
            continue
        wrong += 1
        print(f"{p['admission_id']}  {l['quirk']}  ({l['language']})")
        if truth != got:
            print(f"   expected to flag: {sorted(truth) or 'nothing'}   flagged: {sorted(got) or 'nothing'}")
        if not crit_ok:
            print(f"   critical result in {l['critical_note']} not found")
        for line in shown_notes(p["admission_id"])[0].splitlines():
            print(f"   {line}")
        print(f"   model said: {json.dumps(p['model_output'], ensure_ascii=False)[:400]}")
        if p["flags"]:
            print(f"   flags: {p['flags']}")
    print(f"{wrong} admissions with an error")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
