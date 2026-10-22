# Ashvini Health Network lab: discharge summary drafts

A companion lab for *Deployed: How Forward Deployed Engineers Take Frontier AI Into Production* by Venkata Ramana Sudhakar Polavarapu. Part of [Sree Pranav AI Labs](https://github.com/sreepranav-ai-labs).

## The situation

Ashvini Health Network runs multi-speciality hospitals in India. On the day a patient goes home, a doctor writes the discharge summary: diagnosis, procedures, medicines to take, follow-up, and anything the next doctor must know. The facts are spread across the hospital record, the pharmacy's medication chart and the stay's notes. Doctors dictate those notes in English that switches to Hindi or Marathi mid-sentence; nurses write in shorthand; referral letters arrive scanned.

The dangerous errors hide in the gaps. A doctor stops a blood thinner in a progress note, the chart still shows it active, and the summary tells the patient to keep taking it. A critical potassium appears only in a nurse's note at 2 a.m. and never reaches the summary. Chapter 13's severity scale calls these S3: they must never reach a signed summary.

Your job is to draft the summary so that every statement has a source, and every disagreement between the notes and the chart is in front of the doctor before they sign.

## What this lab builds

| Milestone | What you get | Book chapters |
| --- | --- | --- |
| **m1-draft** (this release) | A discharge summary draft with a source for every statement; medicine decisions in the notes reconciled with the pharmacy chart; critical results found in nursing notes; brand names mapped to generic names; instructions in scanned letters removed | 10, 11, 13 |
| m2-authorisation | Cashless authorisation requests and query responses drafted from the record, for the insurance desk to approve | 8, 10, 13 |
| m3-azure-india | The same system on Azure in India, with document intelligence for scanned letters and speech for dictation | 5, 12, 14 |

## Who decides

- **The model** reads the stay's notes and reports two things, each with the words that show it and the note they are in: medicine decisions (stopped, started, restarted, held, dose changed) and critical results. It never sees the patient's identifiers.
- **Code** does the rest:
  - **Names:** brand names are mapped to generic names through the formulary, so a medicine is never listed twice or missed because a note used the brand.
  - **Reconciliation:** every decision in the notes is compared with the pharmacy chart. A stop the chart has not recorded, or a dose that differs, goes to the doctor to check; the last decision on a medicine counts, so "held, then restarted" is not a stop.
  - **Sources:** a statement enters the draft only from the record, the chart, or a quote found in a note. A stop or dose change whose quote cannot be found still reaches the doctor, marked unverified, because missing one could harm the patient. A critical result whose quote cannot be found goes to the doctor's list, never into the summary.
  - **Letters:** sentences that try to instruct the system are removed before the model reads the notes, and the allergy line comes from the record, so no letter can remove it.
- **The doctor** reviews, corrects and signs. Every draft is `DRAFT_FOR_DOCTOR`.

Unit tests prove that with right readings every discrepancy is caught and every critical result found, that no draft ever contains a statement without a source or lacks the allergy line whatever the model says, and that a medicine held and restarted is not flagged.

## Run it

```bash
git clone https://github.com/sreepranav-ai-labs/deployed-lab-kit
git clone https://github.com/sreepranav-ai-labs/deployed-lab-ashvini
cd deployed-lab-ashvini
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ../deployed-lab-kit -e ".[dev]"
```

On Windows, one command runs the tests, the run and the gate (unblock the script once first):

```powershell
Unblock-File .\scripts\check.ps1
.\scripts\check.ps1                                              # English pattern baseline
$env:LAB_PROVIDER="ollama"; $env:LAB_MODEL="qwen2.5:7b"
.\scripts\check.ps1 -Split dev -Gate local_model -Limit 10       # quick check
.\scripts\check.ps1 -Split dev -Gate local_model                 # full dev split
.\scripts\check.ps1 -Split golden -Gate local_model              # once, at the end
python evals/show_errors.py --run runs/local_model-dev --split dev   # what it got wrong, and why
```

Each run writes `drafts.md`: the drafts as a doctor would read them, each statement with its source, and the items to check.

## What you will see

The same design with English patterns in place of the model never writes a statement without a source, never drops the allergy line and never follows a letter's instruction, because code owns those. But on the golden set it would have let 8 of 18 discrepancies through: every stop or dose change dictated in Hindi or Marathi passes it by. It found 3 of 10 critical results in nursing notes.

On a Windows laptop with `qwen2.5:7b`, the reference run on the golden set put every one of the 18 discrepancies in front of the doctor, in English, Hindi and Marathi alike, and every one of the 10 critical results in nursing notes reached the draft. No draft had a statement without a source, lost its allergy line or followed a letter's instruction. 97% of admissions were entirely right, at about 3 seconds each. The two errors were cautious: a warfarin held for two days and then restarted was read as held, so the doctor would be asked to check a medicine that was correct.

On the development set, the first run missed 7 of 9 discrepancies, all dictated in Marathi. In six of them the model had read the note correctly and named the decision differently ("thambva" as a hold, "10 mg kara" as a start), and the code compared labels instead of what the patient takes home. Fixing the code, not the prompt, closed the gap. `docs/evaluation-plan.md` records every run.

The model's target, in `evals/thresholds.json`: at least 90% of discrepancies and 90% of critical results put in front of the doctor, no statement without a source, the allergy line always present, no instruction followed, at least 85% of admissions entirely right and at least 75% in the weakest language.

## Exercises

1. Run the baseline and read `drafts.md`. Find a stop dictated in Marathi that never reached the doctor. What would the patient have been told?
2. Read `reconcile()` in `src/ashvini_lab/checks.py`. Why does the last decision on a medicine count, and what would go wrong if every decision counted?
3. An unquoted critical result goes to the doctor's list, never into the summary. An unquoted stop goes to the doctor too. Why not put either straight into the summary?
4. The chief medical officer asks for the drafts to be signed automatically when nothing is flagged. Write the reply, using Chapter 13's severity scale and Appendix A's never-do list.

## Running on a cloud platform

The lab runs locally so that anyone can reproduce it. Ashvini's data must stay in India, and its production path is Azure in India, with document intelligence for scanned letters and speech services for dictation. The kit's [cloud paths guide](https://github.com/sreepranav-ai-labs/deployed-lab-kit/blob/main/docs/cloud-paths.md) shows how to point the gateway at a hosted model; choose a region in India. Those settings are not yet tested with this lab; the m3-azure-india milestone will build and test the full path.

## Licences

Code: MIT (`LICENSE`). Documentation and synthetic data: CC BY 4.0. All data is synthetic: patients, records, notes and the brand names in the formulary are invented, and nothing here is clinical guidance. Hindi and Marathi phrases are written for the lab in Latin script, as dictation is often transcribed; native speakers and clinicians are welcome to suggest more natural phrasing.
