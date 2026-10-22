"""Load the synthetic Ashvini Health Network data: admissions, medication charts, notes, formulary."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8")]


def _csv(name: str) -> list[dict]:
    with (DATA / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@lru_cache(maxsize=None)
def admissions() -> dict[str, dict]:
    return {r["admission_id"]: r for r in _csv("admissions.csv")}


@lru_cache(maxsize=None)
def chart() -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in _csv("medication_chart.csv"):
        r["dose_mg"] = int(r["dose_mg"])
        out[r["admission_id"]][r["medicine"]] = r
    return dict(out)


@lru_cache(maxsize=None)
def notes() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for n in read_jsonl(DATA / "notes.jsonl"):
        out[n["admission_id"]].append(n)
    return {k: sorted(v, key=lambda n: (n["date"], n["note_id"])) for k, v in out.items()}


@lru_cache(maxsize=None)
def formulary() -> dict[str, dict]:
    return {r["generic"]: r for r in _csv("formulary.csv")}


def queue(split: str) -> list[dict]:
    return read_jsonl(DATA / f"queue_{split}.jsonl")


def labels(split: str) -> list[dict]:
    return read_jsonl(DATA / f"labels_{split}.jsonl")
