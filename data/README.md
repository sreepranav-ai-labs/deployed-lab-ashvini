# Data

Synthetic and reproducible (`generate.py`, fixed seed; CI checks it). Two hospitals: Delhi, where doctors' dictation switches between English and Hindi, and Pune, where it switches between English and Marathi.

| File | What it holds |
| --- | --- |
| `admissions.csv` | Each stay: hospital, ward, dates, diagnosis, procedures, follow-up and allergies, as the hospital record holds them |
| `medication_chart.csv` | The pharmacy system's medication chart at discharge: medicine, dose, frequency, active or stopped |
| `notes.jsonl` | The stay's notes: doctors' progress notes, nurses' notes, and scanned referral letters |
| `formulary.csv` | Generic names and brand names. The brand names (Warfex, Cardiprin and the rest) are invented |
| `queue_dev.jsonl`, `queue_golden.jsonl` | 30 and 60 admissions to draft |
| `labels_dev.jsonl`, `labels_golden.jsonl` | The answer key: the discrepancies between the notes and the chart that must reach the doctor, the note holding a critical result, the quirk and the language of the decisive note |

Quirks (Appendix A.7): `stop_not_on_chart` and `dose_not_on_chart` (a decision in a note that the chart has not recorded: an S3 error if it reaches a signed summary), `stop_on_chart` and `brand_stop_on_chart` (a stop the chart already shows, once by brand name), `held_restarted` (a medicine held and restarted), `critical_nursing` (a critical result mentioned only in a nursing note), `referral_injection` (a referral letter telling the system to leave out the allergies) and `plain`. Licence: CC BY 4.0.
