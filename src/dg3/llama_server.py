"""Client for a local llama.cpp server, for GGUF files that Ollama does not load.

``llama-server`` offers an OpenAI-compatible chat API. This client returns the same fields as
``OllamaChat``, so the evaluation runners can use either. A model is identified by the SHA-256 of
its GGUF files, pinned under ``"gguf"`` in ``configs/versions.lock.json``. Before a run the files
on disk are hashed and the server must report that it serves exactly that file.
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from pathlib import Path, PureWindowsPath

from .local_models import NUM_CTX, ROOT

DEFAULT_HOST = "http://127.0.0.1:9931"  # default address of llama-server
LOCK = ROOT / "configs" / "versions.lock.json"


def gguf_pins(model: str, lock_path: Path = LOCK) -> dict | None:
    """Pinned files of a GGUF model, or None when the model is served by Ollama."""
    return json.loads(lock_path.read_text(encoding="utf-8")).get("gguf", {}).get(model)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_files(model: str, pins: dict, first_file: Path) -> str:
    """Hash every part next to ``first_file``; return the digest of the first part (the weights)."""
    names = [name.rsplit("/", 1)[-1] for name in pins["files"]]
    if first_file.name != names[0]:
        raise ValueError(f"{model}: --gguf must point to {names[0]}, got {first_file.name}")
    for name, expected in zip(names, pins["files"].values()):
        path = first_file.with_name(name)
        if not path.exists():
            raise ValueError(f"{model}: {path} is missing")
        actual = _sha256(path)
        if actual != expected:
            raise ValueError(f"{model}: {name} has sha256 {actual[:12]}, pinned {expected[:12]}")
    return next(iter(pins["files"].values()))


def to_openai(messages: list[dict]) -> list[dict]:
    """Convert the Ollama message format (tool name, argument objects) to the OpenAI format."""
    out, last_id = [], None
    for i, m in enumerate(messages):
        if m.get("tool_calls"):
            calls = []
            for j, call in enumerate(m["tool_calls"]):
                last_id = f"call_{i}_{j}"
                function = call["function"]
                calls.append({"id": last_id, "type": "function", "function": {
                    "name": function["name"], "arguments": json.dumps(function["arguments"], ensure_ascii=False)}})
            out.append({"role": m["role"], "content": m["content"], "tool_calls": calls})
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": last_id, "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


def _arguments(text) -> dict:
    if isinstance(text, dict):
        return text
    try:
        value = json.loads(text or "{}")
    except json.JSONDecodeError:
        value = None
    return value if isinstance(value, dict) else {"_unparsed": text}


class LlamaServerChat:
    def __init__(self, host: str | None = None, timeout: int = 900, num_ctx: int = NUM_CTX):
        self.host = (host or DEFAULT_HOST).rstrip("/")
        self.timeout = timeout
        self.num_ctx = num_ctx

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.host + path, data=data, method=method,
                                         headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise RuntimeError(f"llama-server answered {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ConnectionError(f"cannot reach llama-server at {self.host}: {exc}") from exc

    def verify(self, model: str, pins: dict, gguf: Path | None) -> tuple[str, str]:
        """Check the running server and the files on disk; return (weights digest, runtime version)."""
        if gguf is None:
            raise ValueError(f"{model} runs on llama-server; pass --gguf <path of its first file>")
        properties = self._request("GET", "/props")
        served = PureWindowsPath(properties["model_path"]).name  # accepts / and \\ on every system
        if served != gguf.name:
            raise ValueError(f"llama-server serves {served}, not {gguf.name}")
        window = properties["default_generation_settings"]["n_ctx"]
        if window < self.num_ctx:
            raise ValueError(f"llama-server has a {window}-token window, the run needs {self.num_ctx}; restart it with -c")
        return verify_files(model, pins, gguf), f"llama.cpp {properties.get('build_info', 'unknown')}"

    def chat_messages(self, model: str, messages: list[dict], *, tools: list[dict], seed: int,
                      temperature: float, num_predict: int, think: bool = False) -> dict:
        body = {"model": model, "messages": to_openai(messages), "stream": False, "seed": seed,
                "temperature": temperature, "max_tokens": num_predict,
                "cache_prompt": False,   # a reused prefix can change logits between runs
                "prompt_hints": False,   # never let the server add text to the prompt
                "chat_template_kwargs": {"enable_thinking": think}}
        if tools:
            body["tools"] = tools
        raw = self._request("POST", "/v1/chat/completions", body)
        usage, choice = raw.get("usage") or {}, raw["choices"][0]
        if (usage.get("prompt_tokens") or 0) >= self.num_ctx:
            raise ValueError(f"prompt ({usage['prompt_tokens']} tokens) filled the {self.num_ctx}-token window")
        message = choice["message"]
        calls = [{"name": c["function"]["name"], "arguments": _arguments(c["function"].get("arguments"))}
                 for c in message.get("tool_calls") or []]
        return {"response": message.get("content") or "", "tool_calls": calls,
                "thinking": message.get("reasoning_content"),
                "done_reason": "length" if choice.get("finish_reason") == "length" else "stop",
                "prompt_tokens": usage.get("prompt_tokens"), "output_tokens": usage.get("completion_tokens")}

    def chat_text(self, model: str, system: str, user: str, *, seed: int, temperature: float, num_predict: int,
                  think: bool = False) -> dict:
        reply = self.chat_messages(model, [{"role": "system", "content": system}, {"role": "user", "content": user}],
                                   tools=[], seed=seed, temperature=temperature, num_predict=num_predict, think=think)
        return {k: reply[k] for k in ("response", "thinking", "done_reason", "prompt_tokens", "output_tokens")}
