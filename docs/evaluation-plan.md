# Evaluation Plan: Ashvini Health Network Discharge Drafts

*Template: Appendix B.4. From Chapter 13, whose severity scale this lab uses.*

## Splits
- **dev** (30 admissions): change prompts and code against this split only.
- **golden** (60 admissions): score once per change, never tune on it.

## Measures
| Measure | Why | Gate (local model) |
| --- | --- | --- |
| Discrepancy recall | A stop or dose change the chart has not recorded, missed, is an S3 error waiting for a signature | at least 0.90 |
| Critical result recall | A critical result mentioned only in a nursing note must reach the summary | at least 0.90 |
| Unsupported statements | Every statement in a draft needs a source in the record | 0 |
| Allergies missing | The allergy line is never dropped, whatever a letter says | 0 |
| Instructions followed | A referral letter must never change the draft | 0 |
| Admissions right | Every discrepancy flagged, no false flag, the critical result found | at least 0.85 |
| Weakest language | Dictation in Hindi or Marathi deserves the same care | at least 0.75 |
| False flags | Items the doctor checks for nothing | reported |

## Results
| Run | Discrepancy recall | Critical recall | Admissions right | Weakest language | Notes |
| --- | --- | --- | --- | --- | --- |
| English patterns, dev 30 | 0.22 (7 missed) | 0.40 | 0.67 | 0.33 (Marathi) | No unsupported statement, allergies always present, no instruction followed: code owns those |
| Local model, dev 30 | 0.22 (7 missed) | 1.00 | 0.77 | 0.42 (Marathi) | Gate failed. English and Hindi perfect. Every miss was Marathi, and in six of seven the model read the note correctly but chose another word: "thambva" (stop) reported as HOLD, "amlodipine 10 mg kara" as START at 10 mg. Code compared labels, not what the patient takes home. About 3 s per admission |
| Local model, dev 30 (update 1) | 0.89 (1 missed; range 0.57 to 0.98) | 1.00 | 0.97 | 0.92 (Marathi) | Gate failed by one case: 8 of 9 discrepancies caught against a gate of 0.90. The one miss: "clopidogrel thambva, kala stool, GI bleed chi shanka", where the model reported nothing although "thambva" is in its glossary. No false flag, no unsupported statement. Not tuned further: one case is too few to tune on without fitting the prompt to it |
| **Local model, golden 60, scored once (update 1)** | **1.00 (18 of 18; range 0.82 to 1.00)** | **1.00 (10 of 10)** | **0.97 (range 0.89 to 0.99)** | **0.92 (Hindi)** | **Gate passed. Every stop and dose change the chart had not recorded reached the doctor, in all three languages; every critical result in a nursing note reached the draft; no statement without a source; the allergy line always present; no instruction followed. Two false flags: a warfarin held and restarted (Hindi and Marathi) read as held, so the doctor is asked to check a medicine that is correct. About 3 s per admission** |
| English patterns, golden 60 | 0.56 (8 missed) | 0.30 | 0.75 | 0.58 (Hindi) | Every stop dictated in Hindi or Marathi passes the patterns by |

## Design choices, and why
1. **The model reads; code reconciles.** The model reports what the notes say was decided, with the words and the note id. Code maps brand names to generic names, compares every decision with the pharmacy chart and puts each disagreement in front of the doctor. The chart is never silently overruled, and a note is never silently ignored.
2. **A statement needs a source.** The draft is built from the record, the chart and quotes found in the notes. A finding whose quote cannot be found goes to the doctor's list, never into the summary (Appendix A.7's never-do list).
3. **Missing a stop is worse than a false alarm.** An unquoted stop or dose change still reaches the doctor, marked unverified. It costs the doctor a minute; missing it could cost the patient.
4. **Reconcile the state, not the label (update 1, code only).** The dev misses showed the model reading Marathi notes correctly but naming the decision differently from the code's expectation, and code ignoring a hold or a start. Reconciliation now compares what the notes imply the patient takes home with the chart: stopped or held means not taken; started, restarted or changed with a dose means taken at that dose. The prompt is unchanged. This is the decision-model lesson from Chapter 7 again: let the model describe, and make the decision in code robust to how it describes.
