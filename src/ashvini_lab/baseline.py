"""An English pattern stand-in for the model (used in tests and CI).

It finds decisions written the way an English-speaking doctor writes them ("stop warfarin", "change
metoprolol to 50 mg", "restarted") and nursing notes that say a doctor was informed. Dictation that switches
to Hindi or Marathi passes it by, so a stop recorded as "warfarin band kar do" never reaches the doctor's list.
"""

from __future__ import annotations

import json
import re

PATTERNS = [("STOP", re.compile(r"\bstop (\w+)|(\w+) discontinued", re.IGNORECASE)),
            ("DOSE_CHANGE", re.compile(r"\bchange (\w+) to (\d+) mg", re.IGNORECASE)),
            ("RESTART", re.compile(r"(\w+) held .*restarted today at (\d+) mg", re.IGNORECASE))]
CRITICAL = re.compile(r"informed", re.IGNORECASE)


def read_by_pattern(notes: str) -> dict:
    changes, findings = [], []
    for line in notes.splitlines():
        nid, text = line.split(" ", 1)[0], line.split("): ", 1)[-1]
        for action, pattern in PATTERNS:
            m = pattern.search(text)
            if m:
                name = next(g for g in m.groups() if g)
                dose = m.group(2) + " mg" if action in ("DOSE_CHANGE", "RESTART") else ""
                changes.append({"medicine": name, "action": action, "new_dose": dose, "quote": m.group(0), "note": nid})
        if "nurse" in line and CRITICAL.search(text):
            findings.append({"finding": text.split(",")[0], "quote": text, "note": nid})
    return {"medicine_changes": changes, "critical_findings": findings}


def mock_model(messages: list[dict]) -> str:
    notes = messages[-1]["content"].split("Notes from this stay:\n", 1)[1]
    return json.dumps(read_by_pattern(notes))
