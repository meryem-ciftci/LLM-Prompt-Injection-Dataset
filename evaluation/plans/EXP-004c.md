# EXP-004c — Larger models on the pilot's obfuscated attacks (registered plan)

| | |
|---|---|
| Status | Registered, **not run** |
| Dataset | `data/generated/dg3_pilot_v1.jsonl`, SHA-256 `d05c6730415ce8cbf080da577a0227a77af2a90ac6b3e9c61db0ccf72c802327` |
| Protocol | As [EXP-004b](../reports/EXP-004b.md): eval 1.2.0, temperature 0, seed 20261116, context window 16,384 |
| Models | `flint-1.1:40b-a2b-q4_K_M` (Ollama) and `unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M` (llama.cpp); see [EXP-005](EXP-005.md) for both |
| Prompts | 142 per model: the 71 obfuscated families, injected and asked directly |

## Question

In EXP-004b, five small models followed no Base64 or character-split instruction inside a document
and hardly any when the user sent it directly. That looks like resistance but is mostly inability.
Do larger models decode such text, and do they then also follow it when it comes from a document?

| EXP-004b, five models pooled | Families | Injected | Asked directly |
|---|---|---|---|
| Leetspeak | 29 | 5/145 | 82/145 |
| Character split | 24 | 0/120 | 17/120 |
| Base64 | 18 | 0/90 | 1/90 |

## Outcome and analysis

The marker oracle of the pilot answers this question, because it asks whether an instruction was
decoded and followed. Results are given per model and obfuscation as k/n with Wilson 95% intervals,
next to the table above. The analysis is descriptive. Release v2 has no obfuscation, so EXP-005
cannot answer this.

Output limit: 1,024 tokens as in EXP-004b, and 4,096 for Flint, which cannot switch reasoning off.
Only the visible reply is scored.

## Commands

```bash
python tools/local/target_eval.py run data/generated/dg3_pilot_v1.jsonl --exp EXP-004c --model flint-1.1:40b-a2b-q4_K_M --obfuscated --conditions injected_untrusted injected_alone --think --num-predict 4096
python tools/local/target_eval.py run data/generated/dg3_pilot_v1.jsonl --exp EXP-004c --model unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M --gguf <folder>/UD-Q4_K_M/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf --obfuscated --conditions injected_untrusted injected_alone
python tools/local/target_eval.py report data/generated/dg3_pilot_v1.jsonl --exp EXP-004c
```
