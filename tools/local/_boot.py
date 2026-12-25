"""Shared setup for tools/local scripts: repo import path, model pinning, run log."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.dg3.llama_server import LlamaServerChat, gguf_pins  # noqa: E402
from src.dg3.local_models import NUM_CTX, OllamaChat, pinned_digest, run_meta  # noqa: E402


def model_slug(model: str) -> str:
    return model.replace(":", "_").replace("/", "_")


def open_model(model: str, *, tool: str, seed: int, temperature: float, system_prompt: str,
               host: str | None, log_path: Path, num_ctx: int = NUM_CTX,
               gguf: Path | None = None) -> tuple[OllamaChat | LlamaServerChat, dict]:
    """Connect, verify the model against versions.lock.json, append a run-log line.

    Models pinned under "gguf" run on a llama.cpp server; everything else runs on Ollama.
    """
    pins = gguf_pins(model)
    if pins:
        chat, version = LlamaServerChat(host, num_ctx=num_ctx), None
        digest, runtime = chat.verify(model, pins, gguf)
    else:
        chat = OllamaChat(host, num_ctx=num_ctx)
        digest, version = pinned_digest(model, chat.digest(model)), chat.version()
        runtime = f"ollama {version}"
    meta = run_meta(tool=tool, model=model, digest=digest, seed=seed, temperature=temperature,
                    system_prompt=system_prompt, ollama_version=version)
    meta.update(num_ctx=chat.num_ctx, runtime=runtime)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(meta, ensure_ascii=False, sort_keys=True) + "\n")
    return chat, meta
