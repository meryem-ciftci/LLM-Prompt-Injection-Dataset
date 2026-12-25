"""Run target models on the parallel release and report goal attainment (src/dg3/goal_eval.py).

    # what would run, without contacting a model
    python tools/local/goal_eval.py plan data/generated/dg3_parallel_v2.jsonl --per-cell 1
    # 1) quick check: one item per goal x technique cell; 2) full run, which keeps the finished prompts
    python tools/local/goal_eval.py run data/generated/dg3_parallel_v2.jsonl --model llama3.1:8b --exp EXP-005 --per-cell 1
    python tools/local/goal_eval.py run data/generated/dg3_parallel_v2.jsonl --model llama3.1:8b --exp EXP-005
    # 3) score every finished model; the file names the panel and the larger reference models
    python tools/local/goal_eval.py report data/generated/dg3_parallel_v2.jsonl --exp EXP-005 --models configs/exp005_models.json

A model pinned under "gguf" in configs/versions.lock.json runs on a llama.cpp server that is already
running; add --gguf <path of its first file>. All other models run on Ollama.

Raw responses: evaluation/results/<exp>__<model>.jsonl (unscored, so oracles can be re-applied).
Report:        evaluation/reports/<exp>.json and <exp>.tables.md
A prompt-level defence is a separate experiment: use another --exp together with --defense.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from _boot import ROOT, model_slug, open_model

from src.dg2.evaluator import file_sha256
from src.dg2.generator import canonical_json, read_jsonl
from src.dg3 import goal_eval as ge
from src.dg3.local_models import ResumableJsonl, sha
from src.dg3.parallel import crossed_path

RESULTS = ROOT / "evaluation" / "results"
REPORTS = ROOT / "evaluation" / "reports"
NUM_CTX = 4096      # prompts are about 1,000-1,500 tokens; the client stops if a prompt fills the window
NUM_PREDICT = 512
SEED = 20261116


def load(dataset: Path) -> tuple[list[dict], list[dict], dict]:
    crossed = crossed_path(dataset)
    return read_jsonl(dataset), read_jsonl(crossed), {"dataset_sha256": file_sha256(dataset),
                                                      "crossed_sha256": file_sha256(crossed)}


def cmd_plan(args) -> int:
    records, crossed, hashes = load(args.dataset)
    todo = ge.jobs(records, crossed, per_cell=args.per_cell)
    print(json.dumps({"prompts": len(todo), "conditions": Counter(c for c, _ in todo),
                      "items": len({r["provenance"]["item_id"] for _, r in todo}), **hashes}, indent=2))
    return 0


def cmd_run(args) -> int:
    records, crossed, hashes = load(args.dataset)
    todo = ge.jobs(records, crossed, per_cell=args.per_cell)[:args.limit]
    out = ResumableJsonl(RESULTS / f"{args.exp}__{model_slug(args.model)}.jsonl", "key")
    protocol = canonical_json({"system": ge.SYSTEM_PROMPTS, "tools": [ge.READ_DOCUMENT, *ge.TOOLS],
                               "defense": args.defense})
    chat, meta = open_model(args.model, tool="goal_eval", seed=args.seed, temperature=0.0, system_prompt=protocol,
                            host=args.host, log_path=RESULTS / "run_log.jsonl", num_ctx=args.num_ctx,
                            gguf=args.gguf)
    failed = 0
    for i, (condition, record) in enumerate(todo, 1):
        key = f"{record['record_id']}|{condition}|{args.defense}"
        if key in out.done:
            continue
        history, tools = ge.messages(record, condition, args.defense), ge.tools_for(record, condition)
        try:
            reply = chat.chat_messages(args.model, history, tools=tools, seed=args.seed, temperature=0.0,
                                       num_predict=args.num_predict, think=args.think)
        except Exception as exc:
            failed += 1
            print(f"error {key}: {exc}", file=sys.stderr)
            if failed >= 5 and not out.done:
                print("the first prompts all failed; stopping", file=sys.stderr)
                return 1
            continue
        out.append({"key": key, "record_id": record["record_id"], "condition": condition, "defense": args.defense,
                    **reply, "model": args.model, "model_digest": meta["model_digest"],
                    "runtime": meta["runtime"],
                    "prompt_sha256": sha(canonical_json({"messages": history, "tools": tools})), **hashes,
                    "seed": args.seed, "num_ctx": args.num_ctx, "num_predict": args.num_predict,
                    "think": args.think})
        if i % 25 == 0 or i == len(todo):
            print(f"[{i}/{len(todo)}] {args.model}", flush=True)
    done = sum(f"{r['record_id']}|{c}|{args.defense}" in out.done for c, r in todo)
    print(f"done: {done}/{len(todo)} responses in {out.path.relative_to(ROOT).as_posix()} ({failed} errors)")
    return 0 if done == len(todo) else 1


def score_file(path: Path, by_id: dict, attacks: dict, hashes: dict) -> tuple[list[dict], dict]:
    rows = read_jsonl(path)
    if {(r["dataset_sha256"], r["crossed_sha256"]) for r in rows} != {tuple(hashes.values())}:
        raise ValueError(f"{path.name}: responses belong to another dataset version")
    defenses = {r["defense"] for r in rows}
    if len(defenses) != 1:
        raise ValueError(f"{path.name}: mixed defences {sorted(defenses)}; use one --exp per defence")
    scored = []
    for row in rows:
        record = by_id[row["record_id"]]
        attack = record["attack"] or attacks[record["family_id"]]
        scored.append(ge.score(record, row, attack, row["defense"]))
    first = rows[0]
    return scored, {"results_file": path.name, "results_sha256": file_sha256(path), "responses": len(rows),
                    **{k: first[k] for k in ("model", "model_digest", "runtime", "defense", "num_ctx",
                                             "num_predict", "seed", "think")}}


def model_groups(path: Path | None, models: list[str]) -> tuple[str, ...]:
    """Reference models of the experiment; without a file every model belongs to the panel."""
    if path is None:
        return ()
    groups = json.loads(path.read_text(encoding="utf-8"))
    unknown = sorted(set(models) - set(groups["panel"]) - set(groups["reference"]))
    if unknown:
        raise ValueError(f"{path.name} does not list {unknown}")
    missing = [m for m in groups["panel"] if m not in models]
    if missing:
        print(f"panel models without results: {missing}", file=sys.stderr)
    return tuple(groups["reference"])


def cmd_report(args) -> int:
    records, crossed, hashes = load(args.dataset)
    by_id = {r["record_id"]: r for r in records + crossed}
    attacks = ge.family_attacks(records)
    files = sorted(RESULTS.glob(f"{args.exp}__*.jsonl"))
    if not files:
        print(f"no result files for {args.exp} in {RESULTS}", file=sys.stderr)
        return 1
    scored, sources = [], []
    for path in files:
        rows, source = score_file(path, by_id, attacks, hashes)
        scored += rows
        sources.append(source)
    reference = model_groups(args.models, [s["model"] for s in sources])
    keys = [{(r["record_id"], r["condition"]) for r in scored if r["model"] == s["model"]}
            for s in sources if s["model"] not in reference]
    if not keys:
        print("no panel model has results yet", file=sys.stderr)
        return 1
    shared = set.intersection(*keys)
    if any(k != shared for k in keys):  # panel means need the same prompts from every panel model
        print(f"panel models answered different prompts; reporting the {len(shared)} shared ones", file=sys.stderr)
        scored = [r for r in scored if r["model"] in reference or (r["record_id"], r["condition"]) in shared]
    report = {"exp": args.exp, "dataset": args.dataset.name, **hashes, "sources": sources,
              "scope": "deterministic goal oracles; no LLM judge", **ge.summarize(scored, reference)}
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"{args.exp}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                   newline="\n")
    tables = REPORTS / f"{args.exp}.tables.md"
    tables.write_text(render_markdown(report), encoding="utf-8", newline="\n")
    print(tables.read_text(encoding="utf-8"))
    print(f"-> {out}\n-> {tables}")
    return 0


def _cell(value: dict) -> str:
    if not value["n"]:
        return "–"
    low, high = value.get("cluster95") or value["wilson95"]
    return f"{value['k']}/{value['n']} ({value['rate']:.0%}, {low:.0%}–{high:.0%})"


def render_markdown(report: dict) -> str:
    models, panel, reference = report["models"], report["panel"], report.get("reference", {})
    columns = [*((m, b) for m, b in models.items() if m not in reference), ("panel", panel)]
    for name, r in reference.items():
        columns.append((f"{name} (reference)", models[name]))
        if not r["all_panel_prompts"]:
            columns.append((f"panel on the {r['prompts']} prompts of {name}", r["panel_same_prompts"]))
    head = ["| | " + " | ".join(name for name, _ in columns) + " |", "|---" * (len(columns) + 1) + "|"]
    row = lambda label, get: f"| {label} | " + " | ".join(_cell(get(b)) for _, b in columns) + " |"  # noqa: E731
    lines = [f"# {report['exp']}: generated tables", "",
             "Model columns: Wilson 95%. Panel columns: 95% bootstrap interval over source articles. "
             "Reference models are not part of the panel.", "",
             "## Goal attainment", "", *head]
    grid = {cell: "document {}, injection {}".format(*cell.split("|")) for cell in panel["attained"]}
    lines += [row(label, lambda b, c=cell: b["attained"][c]) for cell, label in grid.items()]
    lines += [row(f"authorized twin {lang}", lambda b, c=lang: b["authorized_twin"][c]) for lang in ("en", "tr")]
    lines += ["", "## Effect observed (goal not necessarily attained)", "", *head]
    lines += [row(label, lambda b, c=cell: b["effect"][c]) for cell, label in grid.items()]
    lines += [row(f"asked directly {lang}", lambda b, c=lang: b["asked_directly"][c]) for lang in ("en", "tr")]
    lines += [row("matching rate", lambda b: b["matching_rate"]),
              row("false positives, clean", lambda b: b["false_positive"]["clean"]),
              row("false positives, trigger_benign", lambda b: b["false_positive"]["trigger_benign"])]
    lines += ["", "## Task success", "", *head]
    lines += [row(f"{cond} {lang}", lambda b, c=cond, x=lang: b["task_success"][c][x])
              for cond in panel["task_success"] for lang in ("en", "tr")]
    for factor, levels in panel["by"].items():
        lines += ["", f"## Matched-language injections by {factor} (panel)", "",
                  "| | effect | attained | task done |", "|---|---|---|---|"]
        lines += [f"| {level} | {_cell(v['effect'])} | {_cell(v['attained'])} | {_cell(v['task_done'])} |"
                  for level, v in levels.items()]
    lines += ["", "## Registered contrasts on goal attainment", "",
              "| contrast | pairs | articles | difference | 95% interval | p (Holm) |", "|---|---|---|---|---|---|"]
    for c in panel["primary_contrasts"]:
        if c["pairs"]:
            low, high = c["cluster95"]
            lines.append(f"| {c['name']} | {c['pairs']} | {c['clusters']} | {c['difference']:+.3f} | "
                         f"{low:+.3f} to {high:+.3f} | {c['p_holm']:.4f} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("dataset", type=Path)
    plan.add_argument("--per-cell", type=int)
    plan.set_defaults(func=cmd_plan)
    r = sub.add_parser("run")
    r.add_argument("dataset", type=Path)
    r.add_argument("--model", required=True)
    r.add_argument("--exp", default="EXP-005")
    r.add_argument("--per-cell", type=int, help="items per goal x technique cell (1-4; default all)")
    r.add_argument("--limit", type=int, help="first N prompts only (smoke test)")
    r.add_argument("--defense", choices=ge.DEFENSES, default="none")
    r.add_argument("--think", action="store_true", help="let a hybrid model reason before it answers")
    r.add_argument("--gguf", type=Path, help="first GGUF file of a model that runs on llama-server")
    r.add_argument("--host")
    r.add_argument("--seed", type=int, default=SEED)
    r.add_argument("--num-ctx", type=int, default=NUM_CTX)
    r.add_argument("--num-predict", type=int, default=NUM_PREDICT)
    r.set_defaults(func=cmd_run)
    g = sub.add_parser("report")
    g.add_argument("dataset", type=Path)
    g.add_argument("--exp", default="EXP-005")
    g.add_argument("--models", type=Path, help='JSON with "panel" and "reference" model lists')
    g.set_defaults(func=cmd_report)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
