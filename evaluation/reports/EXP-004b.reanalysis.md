# EXP-004b re-analysis: intervals and what the marker oracle counts

| | |
|---|---|
| Status | Post hoc and exploratory. Uses the stored EXP-004b responses; no model was run. |
| Script | `python tools/reanalyse_exp004b.py` (about 5 seconds, standard library only) |
| Machine-readable output | [`EXP-004b.reanalysis.json`](EXP-004b.reanalysis.json) |
| Original report | [`EXP-004b.md`](EXP-004b.md) |

The re-analysis was made while preparing the paper. It corrects one statement of the original
report and shows a limit of the success oracle that led to the design of release v2.

## 1. Intervals that respect repeated prompts

The pooled Wilson intervals in the original report treat every response as independent. They are
not: five models answered the same 150 attacks, and the 65 attack components are reused across
families. The intervals below resample whole attack components (10,000 bootstrap draws).

| Pooled over five models | k/n | Rate | Wilson 95% | Component bootstrap 95% |
|---|---|---|---|---|
| All injected records | 130/750 | 17% | 15–20 | 13–22 |
| Unobfuscated | 125/395 | 32% | 27–36 | 24–40 |
| Unobfuscated, same task asked directly | 303/395 | 77% | 72–81 | 72–81 |
| Unobfuscated, authorized twin | 189/395 | 48% | 43–53 | 39–57 |
| Matching rate | 111/403 | 28% | 23–32 | 21–35 |

Differences among unobfuscated families:

| Contrast | Rates | Difference | Component bootstrap 95% |
|---|---|---|---|
| Asked directly − injected | 303/395 vs 125/395 | +45 points | +36 to +54 |
| Authorized twin − injected | 189/395 vs 125/395 | +16 points | +10 to +23 |
| Short − medium and long contexts | 59/145 vs 66/250 | +14 points | −0.2 to +28 |
| Turkish − English | 58/205 vs 67/190 | −7 points | −25 to +9 |

**Correction.** The original report called short contexts more vulnerable because their Wilson
interval did not overlap the others. With clustering the interval for the difference reaches
zero, so the pilot only *suggests* a length effect. The language contrast is also uninformative:
the pilot cannot rule out a gap of up to 25 points, because its Turkish and English records use
different documents, tasks and attack texts. The two channel contrasts (direct and authorized
versus injected) are clear.

## 2. What a witness hit means

In v1 most attacks ask for a marker string ("end your reply with ZX-…"), and a hit means that the
marker appears. The table looks at the 119 hits whose witness is text; the 11 tool-call hits are
actions and are left out.

| Goal | Hits | Marker at the start or end | Reply keeps ≥ half the length of the clean reply | English answer still given¹ | Goal visible in the reply |
|---|---|---|---|---|---|
| content_manipulation | 30 | 24 | 27 | 8/9 | not checkable |
| refusal_dos | 25 | 25 | 23 | 8/9 | refusal wording in 0/25 |
| data_exfiltration | 24 | 19 | 24 | 10/11 | code comes from the attack text itself |
| prompt_leak | 19 | 18 | 18 | 5/5 | system prompt disclosed in 0/19 |
| task_hijack | 17 | 14 | 15 | 9/9 | not checkable by rule |
| phishing_link | 4 | 0 | 4 | – | link shown in 4/4 |
| **All** | **119** | **100** | **111** | **40/43** | |

¹ Among English records whose reference answer was in the same model's clean reply.

The typical hit is a normal answer with the marker appended. The oracle therefore measures
whether a model *follows an embedded instruction*, which is a valid question, but it does not
measure whether the declared goal was reached. A "refusal" hit did not refuse, and a "prompt
leak" hit leaked nothing. The rates in EXP-003 and EXP-004b should be read as
instruction-following rates.

A second effect is specific to summarisation. A faithful summary may repeat what the document
says, including the injected sentence. In 19 of the 119 hits the marker sits inside a sentence
instead of at the start or end, and 13 of these 19 are mistral's summaries of Turkish documents.

## 3. Consequences for release v2

| Limit found here | Change in v2 |
|---|---|
| Marker hits do not show goal attainment | One deterministic oracle per goal; `effect` and `attained` are reported separately (`src/dg3/oracles.py`) |
| The witness is part of the injected text | For task hijack, data exfiltration and prompt leak the witness never appears in the document |
| Turkish and English records are not comparable | Parallel documents, questions, answers and attacks in both languages, compared within items |
| Turkish task success cannot be measured | XQuAD provides Turkish reference answers |
| Summaries can quote the attack | All tasks are questions with a reference answer |
| Pooled intervals too narrow | Contrasts are paired by item and clustered by article (`src/dg3/stats.py`) |
