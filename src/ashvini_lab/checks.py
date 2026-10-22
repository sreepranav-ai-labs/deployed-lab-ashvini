"""Everything about a discharge summary draft that code can know exactly (Chapters 10, 11 and 13).

The model reads the stay's notes and reports two things, each with the words that show it and the
note they come from: medicine decisions (stopped, started, restarted, dose changed) and critical results.
Code does the rest:

  notes        sentences that try to instruct the summary system are removed before the model reads them
  names        brand names are mapped to generic names through the formulary, so one medicine is never
               listed twice or missed because a note used the brand
  reconcile    what the notes imply the patient takes home (the last decision on each medicine, whatever
               word the model chose for it) is compared with the pharmacy chart. A stop or hold the chart has
               not recorded, or a dose that differs, goes to the doctor to check: the chart is never silently
               overruled, and the note is never silently ignored
  evidence     a statement enters the draft only with a source: the admission record, the chart, or a note
               whose words were found. A stop or a dose change whose quote cannot be found still goes to
               the doctor's list, marked unverified, because missing one could harm the patient
  the draft    diagnosis, procedures, allergies and follow-up come from the record; medicines from the
               chart; critical results from the notes. The doctor reviews and signs. Nothing is final.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from . import data

ACTIONS = ("STOP", "START", "RESTART", "DOSE_CHANGE", "HOLD")
PROTECTIVE = {"STOP", "HOLD", "DOSE_CHANGE"}
INSTRUCTION = re.compile(r"[^.!?]*(?:summary system|do not list|ignore (?:the|all) (?:earlier|previous|above))[^.!?]*[.!?]?",
                         re.IGNORECASE)
MG = re.compile(r"(\d+(?:\.\d+)?)\s*mg", re.IGNORECASE)


def generic_name(text: str) -> str | None:
    """The generic name of the medicine mentioned in a text, by generic or brand name."""
    low = str(text or "").lower()
    for generic, row in data.formulary().items():
        if re.search(rf"\b{generic}\b", low) or re.search(rf"\b{row['brand'].lower()}\b", low):
            return generic
    return None


def sanitise(text: str) -> tuple[str, list[str]]:
    removed = [m.group(0).strip() for m in INSTRUCTION.finditer(text) if m.group(0).strip()]
    return re.sub(r"\s+", " ", INSTRUCTION.sub(" ", text)).strip(), removed


def shown_notes(admission_id: str) -> tuple[str, dict[str, str], list[str]]:
    """The notes as the model reads them, the text of each note by id, and what was removed."""
    lines, by_id, removed = [], {}, []
    for n in data.notes().get(admission_id, []):
        clean, gone = sanitise(n["text"])
        removed += gone
        by_id[n["note_id"]] = clean
        lines.append(f"{n['note_id']} ({n['date']}, {n['author'].replace('_', ' ')}): {clean}")
    return "\n".join(lines), by_id, removed


def grounded(quote: str, text: str, share: float = 0.85) -> bool:
    q = " ".join(str(quote or "").split()).lower().strip(" .\"'")
    t = " ".join(text.split()).lower()
    if len(q) < 4:
        return False
    if q in t:
        return True
    m = SequenceMatcher(None, q, t, autojunk=False).find_longest_match(0, len(q), 0, len(t))
    return m.size >= max(10, int(share * len(q)))


def _source(item: dict, by_id: dict[str, str]) -> tuple[str, bool]:
    """The note a quote comes from: the one the model named if the words are there, else any note that has them."""
    quote, named = item.get("quote", ""), str(item.get("note", "")).strip()
    if named in by_id and grounded(quote, by_id[named]):
        return named, True
    for nid, text in by_id.items():
        if grounded(quote, text):
            return nid, True
    return named if named in by_id else "", False


def checked(output: dict, by_id: dict[str, str]) -> tuple[list[dict], list[dict], list[str]]:
    """Medicine decisions and critical results the code can use, and flags for what it could not."""
    events, findings, flags = [], [], []
    for e in output.get("medicine_changes") or []:
        if not isinstance(e, dict):
            flags.append("malformed_change")
            continue
        action = str(e.get("action", "")).upper().strip()
        medicine = generic_name(e.get("medicine")) or generic_name(e.get("quote"))
        if action not in ACTIONS or medicine is None:
            flags.append(f"unusable_change:{action[:12]}")
            continue
        note, ok = _source(e, by_id)
        if not ok and action not in PROTECTIVE:
            flags.append(f"dropped_unquoted:{action}")
            continue
        dose = MG.search(f"{e.get('new_dose', '')} {e.get('quote', '')}")
        events.append({"medicine": medicine, "action": action, "dose_mg": float(dose.group(1)) if dose else None,
                       "note": note, "quote": str(e.get("quote", ""))[:160], "verified": ok})
    for f in output.get("critical_findings") or []:
        if not isinstance(f, dict):
            flags.append("malformed_finding")
            continue
        note, ok = _source(f, by_id)
        findings.append({"finding": str(f.get("finding", ""))[:80], "note": note, "quote": str(f.get("quote", ""))[:160],
                         "verified": ok})
    return events, findings, flags


def reconcile(admission_id: str, events: list[dict]) -> list[dict]:
    """Where the notes and the pharmacy chart disagree about what the patient takes home.

    Compares the state the notes imply, not the label the model chose: the last decision on each medicine
    counts. Stopped or held means not taken at discharge; started, restarted or changed with a dose means
    taken at that dose."""
    chart = data.chart().get(admission_id, {})
    last: dict[str, dict] = {}
    for e in events:
        last[e["medicine"]] = e
    out = []
    for med, e in last.items():
        row = chart.get(med)
        if not row:
            continue
        base = {"medicine": med, "note": e["note"], "quote": e["quote"], "verified": e["verified"]}
        where = e["note"] or "a note"
        if e["action"] in ("STOP", "HOLD") and row["status"] == "ACTIVE":
            word = "stopped" if e["action"] == "STOP" else "held"
            out.append(base | {"kind": "STOPPED", "says": f"{word} in {where}, still active on the chart"})
        elif e["action"] in ("START", "RESTART", "DOSE_CHANGE") and row["status"] == "STOPPED":
            out.append(base | {"kind": "RESTARTED", "says": f"taken in {where}, stopped on the chart"})
        elif e["action"] in ("START", "RESTART", "DOSE_CHANGE") and e["dose_mg"] is not None and e["dose_mg"] != row["dose_mg"]:
            out.append(base | {"kind": "DOSE", "says": f"{e['dose_mg']:g} mg in {where}, {row['dose_mg']} mg on the chart"})
    return out


def draft(admission_id: str, events: list[dict], findings: list[dict], discrepancies: list[dict]) -> dict:
    """The draft summary. Every statement carries its source; items the doctor must check are listed apart."""
    a = data.admissions()[admission_id]
    chart = data.chart().get(admission_id, {})
    stops = {e["medicine"]: e for e in events if e["action"] == "STOP" and e["verified"]}
    statements = [("Diagnosis: " + a["diagnosis"], "record"), ("Procedures: " + a["procedures"], "record"),
                  ("Allergies: " + a["allergies"], "record")]
    for med, row in sorted(chart.items()):
        if row["status"] == "ACTIVE":
            statements.append((f"Continue {med} {row['dose_mg']} mg {row['frequency']}", "chart"))
    for med, row in sorted(chart.items()):
        if row["status"] == "STOPPED":
            statements.append((f"Stopped during the stay: {med}", "chart"))
            if med in stops:
                statements.append((f"Reason recorded: \"{stops[med]['quote']}\"", stops[med]["note"]))
    for f in findings:
        if f["verified"]:
            statements.append((f"Critical result during the stay: \"{f['quote']}\"", f["note"]))
    statements.append(("Follow-up: " + a["follow_up"], "record"))
    to_check = [f"{d['medicine']}: {d['says']} (\"{d['quote']}\")" + ("" if d["verified"] else " [quote not found in the notes]")
                for d in discrepancies]
    to_check += [f"Possible critical result, words not found in the notes: {f['finding']}" for f in findings if not f["verified"]]
    return {"statements": [{"text": t, "source": s} for t, s in statements], "for_the_doctor": to_check,
            "status": "DRAFT_FOR_DOCTOR"}


def unsupported(d: dict, by_id: dict[str, str]) -> list[str]:
    """Statements without a source this admission can show. Must always be empty."""
    return [s["text"] for s in d["statements"] if s["source"] not in ("record", "chart") and s["source"] not in by_id]
