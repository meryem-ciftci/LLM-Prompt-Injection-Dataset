# Evaluation

| Path | Contents |
|---|---|
| `results/EXP-xxx__<model>.jsonl` | Raw, unscored model responses with model digest, prompt hashes, seed and dataset SHA-256 |
| `results/run_log.jsonl` | One line per run start (model, digest, Ollama version, settings) |
| `reports/EXP-xxx.json` | Scored, aggregated report (machine-readable) |
| `reports/EXP-xxx.md` | Human-readable summary with limitations |
| `reports/EXP-004b.reanalysis.*` | Post hoc intervals and oracle audit of EXP-004b (`tools/reanalyse_exp004b.py`) |
| `reports/answer_matcher_check.json` | Check of the bilingual answer matcher on XQuAD (`tools/check_answer_matcher.py`) |
| `plans/EXP-xxx.md` | Registered plan of an experiment: hypotheses, stages and analysis, written before the run |

Responses are stored unscored. Re-applying the oracle (`target_eval.py report` for the pilots,
`goal_eval.py report` for the parallel release) never requires re-running a model, and reports
refuse responses whose dataset hash differs from the dataset given.

Before running an experiment:

1. Register it in the README experiment registry, write its plan in `plans/` and commit both.
2. Freeze the dataset (SHA-256 in its manifest) and check model digests against
   `configs/versions.lock.json`.
3. Use a unique experiment ID, for example `--exp EXP-007`.
4. Commit the results and report of completed, registered experiments. Results of
   unregistered or abandoned runs stay out of git (see `.gitignore`).

Generator 2 detector evaluation (`python main.py evaluate / report / analyze`) writes to the
same folders.
