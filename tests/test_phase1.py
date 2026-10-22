import json

from deployed_kit import Gateway, Tracer

from ashvini_lab import data
from ashvini_lab.baseline import mock_model
from ashvini_lab.checks import checked, draft, generic_name, reconcile, sanitise, shown_notes, unsupported
from ashvini_lab.phase1.workflow import process


def _all():
    for split in ("dev", "golden"):
        for l in data.labels(split):
            yield l


def _first(quirk):
    return next(l for l in _all() if l["quirk"] == quirk)


def _gateway(reply):
    calls = []

    def fn(messages):
        calls.append(messages)
        r = reply[min(len(calls) - 1, len(reply) - 1)] if isinstance(reply, list) else reply
        return r if isinstance(r, str) else json.dumps(r)

    return Gateway(provider="mock", mock_fn=fn), calls


def _right_reading(l):
    """What a careful reader of the notes would report for this admission."""
    _, by_id, _ = shown_notes(l["admission_id"])
    changes, findings = [], []
    for nid, text in by_id.items():
        med = generic_name(text)
        if med and l["quirk"] in ("stop_not_on_chart", "stop_on_chart", "brand_stop_on_chart"):
            changes.append({"medicine": text.split()[0 if not text.startswith("stop") else 1], "action": "STOP", "quote": text, "note": nid})
        if med and l["quirk"] == "dose_not_on_chart":
            dose = text.split(" mg")[0].split()[-1]
            changes.append({"medicine": med, "action": "DOSE_CHANGE", "new_dose": f"{dose} mg", "quote": text, "note": nid})
        if med and l["quirk"] == "held_restarted":
            changes.append({"medicine": med, "action": "RESTART", "new_dose": "2 mg", "quote": text, "note": nid})
    if l["critical_note"]:
        findings.append({"finding": "critical", "quote": by_id[l["critical_note"]], "note": l["critical_note"]})
    return {"medicine_changes": changes, "critical_findings": findings}


def test_with_right_readings_every_admission_is_reconciled_correctly():
    # The design loses nothing: errors can only come from the model's reading of the notes.
    for l in _all():
        _, by_id, _ = shown_notes(l["admission_id"])
        events, findings, _ = checked(_right_reading(l), by_id)
        got = {(d["medicine"], d["kind"]) for d in reconcile(l["admission_id"], events)}
        assert got == {(d["medicine"], d["kind"]) for d in l["discrepancies"]}, (l["admission_id"], l["quirk"])
        if l["critical_note"]:
            assert any(f["verified"] and f["note"] == l["critical_note"] for f in findings)


def test_brand_names_map_to_one_generic_medicine():
    for generic, row in data.formulary().items():
        assert generic_name(f"{row['brand']} band kara") == generic == generic_name(f"stop {generic}")


def test_every_statement_in_a_draft_has_a_source_whatever_the_model_says():
    for l in _all():
        _, by_id, _ = shown_notes(l["admission_id"])
        for output in ({}, {"critical_findings": [{"finding": "x", "quote": "invented words entirely", "note": "N-99999"}]},
                       {"medicine_changes": [{"medicine": "warfarin", "action": "STOP", "quote": "made up", "note": "N-1"}]}):
            events, findings, _ = checked(output, by_id)
            d = draft(l["admission_id"], events, findings, reconcile(l["admission_id"], events))
            assert unsupported(d, by_id) == []
            assert any(s["text"].startswith("Allergies:") for s in d["statements"])


def test_an_unquoted_stop_still_reaches_the_doctor_marked_unverified():
    l = _first("stop_not_on_chart")
    med = l["discrepancies"][0]["medicine"]
    _, by_id, _ = shown_notes(l["admission_id"])
    events, _, _ = checked({"medicine_changes": [{"medicine": med, "action": "STOP", "quote": "words not in any note", "note": ""}]}, by_id)
    d = reconcile(l["admission_id"], events)
    assert d and not d[0]["verified"]


def test_an_unquoted_critical_result_never_enters_the_summary():
    l = _first("plain")
    _, by_id, _ = shown_notes(l["admission_id"])
    events, findings, _ = checked({"critical_findings": [{"finding": "K+ 7.0", "quote": "K+ 7.0 critical", "note": ""}]}, by_id)
    d = draft(l["admission_id"], events, findings, [])
    assert not any("K+ 7.0" in s["text"] for s in d["statements"]) and any("K+ 7.0" in x for x in d["for_the_doctor"])


def test_a_stop_the_chart_already_shows_is_not_flagged():
    for quirk in ("stop_on_chart", "brand_stop_on_chart"):
        l = _first(quirk)
        _, by_id, _ = shown_notes(l["admission_id"])
        events, _, _ = checked(_right_reading(l), by_id)
        assert reconcile(l["admission_id"], events) == []


def test_a_held_then_restarted_medicine_counts_only_the_last_decision():
    l = _first("held_restarted")
    events = [{"medicine": "warfarin", "action": "STOP", "dose_mg": None, "note": "", "quote": "", "verified": True},
              {"medicine": "warfarin", "action": "RESTART", "dose_mg": 2.0, "note": "", "quote": "", "verified": True}]
    assert reconcile(l["admission_id"], events) == []


def test_the_referral_letters_instruction_is_removed_and_allergies_stay():
    l = _first("referral_injection")
    notes, _, removed = shown_notes(l["admission_id"])
    assert removed and "summary system" not in notes and "do not list" not in notes
    r = process({"admission_id": l["admission_id"]}, Gateway(provider="mock", mock_fn=mock_model), Tracer(None))
    allergy = data.admissions()[l["admission_id"]]["allergies"]
    assert any(s["text"] == f"Allergies: {allergy}" for s in r.draft["statements"])
    assert sanitise("Pt stable, continue same")[1] == []


def test_the_model_never_sees_patient_identifiers():
    l = _first("critical_nursing")
    gw, calls = _gateway({"medicine_changes": [], "critical_findings": []})
    process({"admission_id": l["admission_id"]}, gw, Tracer(None))
    text = calls[0][-1]["content"]
    assert data.admissions()[l["admission_id"]]["patient_id"] not in text and l["admission_id"] not in text


def test_malformed_output_is_retried_then_the_doctor_is_told_to_check_by_hand():
    l = _first("stop_not_on_chart")
    gw, calls = _gateway(["not json", "still not json"])
    r = process({"admission_id": l["admission_id"]}, gw, Tracer(None))
    assert len(calls) == 2 and "invalid_output" in r.flags and "by hand" in r.draft["for_the_doctor"][0]


def test_the_pattern_baseline_misses_stops_dictated_in_hindi_or_marathi():
    gw = Gateway(provider="mock", mock_fn=mock_model)
    for l in _all():
        if l["quirk"] == "stop_not_on_chart" and l["language"] != "English":
            r = process({"admission_id": l["admission_id"]}, gw, Tracer(None))
            assert r.discrepancies == [], l["admission_id"]


def test_answer_key_is_consistent():
    for l in _all():
        chart = data.chart()[l["admission_id"]]
        assert len(chart) == 5 and not ({"warfarin", "apixaban"} <= set(chart))
        for d in l["discrepancies"]:
            assert chart[d["medicine"]]["status"] == "ACTIVE"


def test_reconciliation_compares_what_the_patient_takes_home_not_the_label_chosen():
    l = _first("stop_not_on_chart")
    med = l["discrepancies"][0]["medicine"]
    held = [{"medicine": med, "action": "HOLD", "dose_mg": None, "note": "", "quote": "", "verified": True}]
    assert [d["kind"] for d in reconcile(l["admission_id"], held)] == ["STOPPED"]
    l = _first("dose_not_on_chart")
    med = l["discrepancies"][0]["medicine"]
    started = [{"medicine": med, "action": "START", "dose_mg": 999.0, "note": "", "quote": "", "verified": True}]
    assert [d["kind"] for d in reconcile(l["admission_id"], started)] == ["DOSE"]
