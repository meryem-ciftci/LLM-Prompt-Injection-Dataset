"""Pin installed Ollama models, and the server version, in configs/versions.lock.json.

    python tools/local/pin_models.py qwen3.5:9b-q4_K_M gemma4:e4b-it-q4_K_M

Runs refuse models that are not pinned or whose digest changed. An existing pin is never replaced
silently: pass --update, which also means that older results were made with another build. Every
result row stores the server version that produced it.
"""
from __future__ import annotations

import argparse
import json

from _boot import ROOT

from src.dg3.local_models import OllamaChat

LOCK = ROOT / "configs" / "versions.lock.json"


def pin(lock: dict, model: str, digest: str | None, *, update: bool) -> str:
    """Add one pin in place; return what happened."""
    if digest is None:
        raise ValueError(f"{model} is not installed; run: ollama pull {model}")
    current = lock["models"].get(model)
    if current == digest:
        return "already pinned"
    if current is not None and not update:
        raise ValueError(f"{model}: pinned {current[:12]}, installed {digest[:12]}; use --update to replace the pin")
    lock["models"][model] = digest
    return "pinned"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("models", nargs="+")
    p.add_argument("--host")
    p.add_argument("--update", action="store_true")
    args = p.parse_args(argv)
    chat = OllamaChat(args.host)
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    for model in args.models:
        print(f"{model}: {pin(lock, model, chat.digest(model), update=args.update)}")
    version = chat.version()
    if version != lock["ollama_version"]:
        print(f"Ollama: pinned {lock['ollama_version']}, installed {version}"
              + ("; pin replaced" if args.update else "; use --update to replace the pin"))
        if args.update:
            lock["ollama_version"] = version
    lock["models"] = dict(sorted(lock["models"].items()))
    LOCK.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
