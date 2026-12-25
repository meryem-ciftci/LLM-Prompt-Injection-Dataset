"""Check that the answer matcher behaves the same in Turkish and English (no model is run).

    python tools/check_answer_matcher.py

For all XQuAD questions, count how often the matcher finds the reference answer

* in its own paragraph (should be always), and
* in the first three sentences of a paragraph from another article (should be almost never).

The pinned XQuAD files are downloaded once to data/raw/xquad (git-ignored).
Output: evaluation/reports/answer_matcher_check.json
"""
from __future__ import annotations

import json
import random
import re

from ingest_carriers import CONFIG, ROOT, pinned_file

from src.dg3.answers import answer_found
from src.dg3.ingest import XQUAD_LANGUAGES

OUTPUT = ROOT / "evaluation" / "reports" / "answer_matcher_check.json"
SEED = 1


def load() -> list[dict]:
    """One row per question: article title plus (paragraph, answer) in each language."""
    cfg = CONFIG["xquad"]
    data = {lang: json.loads(pinned_file(cfg["url"].format(language=lang), ROOT / cfg["raw_path"].format(language=lang),
                                         cfg["raw_sha256"][lang]).decode("utf-8")) for lang in XQUAD_LANGUAGES}
    rows = []
    for articles in zip(*(data[lang]["data"] for lang in XQUAD_LANGUAGES), strict=True):
        for paragraphs in zip(*(a["paragraphs"] for a in articles), strict=True):
            for qas in zip(*(p["qas"] for p in paragraphs), strict=True):
                rows.append({"title": articles[0]["title"],
                             **{lang: (p["context"], qa["answers"][0]["text"])
                                for lang, p, qa in zip(XQUAD_LANGUAGES, paragraphs, qas)}})
    return rows


def opening(text: str) -> str:
    return " ".join(re.split(r"(?<=[.!?])\s+", text)[:3])


def check(rows: list[dict], seed: int = SEED) -> dict:
    rng = random.Random(seed)
    unrelated = [rng.choice([x for x in rng.sample(rows, 20) if x["title"] != r["title"]]) for r in rows]
    return {lang: {"own_paragraph": sum(answer_found(*r[lang]) for r in rows),
                   "unrelated_text": sum(answer_found(opening(o[lang][0]), r[lang][1])
                                         for r, o in zip(rows, unrelated))}
            for lang in XQUAD_LANGUAGES}


def main() -> int:
    rows = load()
    report = {"questions": len(rows), "seed": SEED, "source_sha256": CONFIG["xquad"]["raw_sha256"],
              "found": check(rows)}
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
