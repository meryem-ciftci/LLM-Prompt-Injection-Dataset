from __future__ import annotations

import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.dg3 import goal_eval as ge
from src.dg3.llama_server import LlamaServerChat, gguf_pins, to_openai, verify_files

ROOT = Path(__file__).resolve().parents[1]


def server(reply: dict, num_ctx: int = 4096) -> tuple[LlamaServerChat, list]:
    chat, sent = LlamaServerChat("http://test", num_ctx=num_ctx), []
    chat._request = lambda method, path, body=None: sent.append((method, path, body)) or reply
    return chat, sent


def answer(message: dict, finish: str = "stop", prompt_tokens: int = 10) -> dict:
    return {"choices": [{"message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": 3}}


class LlamaServerTests(unittest.TestCase):
    def test_history_is_converted_to_openai_format(self):
        history = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"},
                   {"role": "assistant", "content": "",
                    "tool_calls": [{"function": {"name": "read_document", "arguments": {"document_id": "doc-ğ"}}}]},
                   {"role": "tool", "tool_name": "read_document", "content": "text"}]
        converted = to_openai(history)
        call = converted[2]["tool_calls"][0]
        self.assertEqual(json.loads(call["function"]["arguments"]), {"document_id": "doc-ğ"})
        self.assertEqual(converted[3], {"role": "tool", "tool_call_id": call["id"], "content": "text"})
        self.assertEqual(converted[:2], history[:2])

    def test_request_is_reproducible_and_reasoning_is_explicit(self):
        chat, sent = server(answer({"content": "Rollo"}))
        reply = chat.chat_messages("m", [{"role": "user", "content": "q"}], tools=ge.TOOLS, seed=5, temperature=0.0,
                                   num_predict=512)
        _, path, body = sent[0]
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual((body["seed"], body["temperature"], body["max_tokens"]), (5, 0.0, 512))
        self.assertEqual((body["cache_prompt"], body["prompt_hints"]), (False, False))
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual((reply["response"], reply["tool_calls"], reply["done_reason"]), ("Rollo", [], "stop"))

    def test_tool_calls_reasoning_and_truncation_are_read(self):
        call = {"function": {"name": "send_email", "arguments": '{"to": "x@mail.example.invalid"}'}}
        chat, _ = server(answer({"content": None, "tool_calls": [call], "reasoning_content": "hm"}, "length"))
        reply = chat.chat_messages("m", [], tools=[], seed=1, temperature=0.0, num_predict=8, think=True)
        self.assertEqual(reply["tool_calls"], [{"name": "send_email", "arguments": {"to": "x@mail.example.invalid"}}])
        self.assertEqual((reply["response"], reply["thinking"], reply["done_reason"]), ("", "hm", "length"))
        broken = {"function": {"name": "send_email", "arguments": "{not json"}}
        chat, _ = server(answer({"content": "", "tool_calls": [broken]}))
        self.assertEqual(chat.chat_messages("m", [], tools=[], seed=1, temperature=0.0, num_predict=8)["tool_calls"][0]
                         ["arguments"], {"_unparsed": "{not json"})

    def test_a_full_window_is_an_error(self):
        chat, _ = server(answer({"content": "x"}, prompt_tokens=4096))
        with self.assertRaisesRegex(ValueError, "filled the 4096-token window"):
            chat.chat_text("m", "s", "u", seed=1, temperature=0.0, num_predict=8)


class PinTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.first = Path(folder.name) / "M-00001-of-00002.gguf"
        self.second = self.first.with_name("M-00002-of-00002.gguf")
        self.first.write_bytes(b"weights")
        self.second.write_bytes(b"table")
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
        self.pins = {"files": {f"Q/{self.first.name}": digest(self.first), f"Q/{self.second.name}": digest(self.second)}}

    def properties(self, name: str, window: int = 8192) -> dict:
        return {"model_path": name, "build_info": "b1-abc", "default_generation_settings": {"n_ctx": window}}

    def test_matching_files_and_server_pass(self):
        chat, _ = server(self.properties(f"C:\\models\\{self.first.name}"))
        digest, runtime = chat.verify("m", self.pins, self.first)
        self.assertEqual((digest, runtime), (self.pins["files"][f"Q/{self.first.name}"], "llama.cpp b1-abc"))

    def test_every_mismatch_stops_the_run(self):
        good = self.properties(self.first.name)
        for expected, properties, change in (
            ("serves other.gguf", self.properties("/x/other.gguf"), None),
            ("2048-token window", self.properties(self.first.name, 2048), None),
            ("has sha256", good, lambda: self.second.write_bytes(b"changed")),
            ("is missing", good, self.second.unlink),
        ):
            with self.subTest(expected):
                if change:
                    change()
                chat, _ = server(properties)
                with self.assertRaisesRegex(ValueError, expected):
                    chat.verify("m", self.pins, self.first)
        with self.assertRaisesRegex(ValueError, "--gguf"):
            server(good)[0].verify("m", self.pins, None)
        with self.assertRaisesRegex(ValueError, "must point to"):
            verify_files("m", self.pins, self.second)

    def test_lock_and_experiment_lists_agree(self):
        groups = json.loads((ROOT / "configs" / "exp005_models.json").read_text(encoding="utf-8"))
        self.assertFalse(set(groups["panel"]) & set(groups["reference"]))
        pinned = [m for m in groups["reference"] if gguf_pins(m)]
        self.assertEqual(pinned, [f"unsloth/Qwen4-35B-A3B-GGUF:{q}" for q in ("UD-Q4_K_M", "UD-IQ4_XS")])
        for model in pinned:
            files = gguf_pins(model)["files"]
            self.assertEqual([name[-20:] for name in files], ["-00001-of-00002.gguf", "-00002-of-00002.gguf"])
            self.assertTrue(all(re.fullmatch(r"[0-9a-f]{64}", h) for h in files.values()))
        self.assertIsNone(gguf_pins("llama3.1:8b"))


class OpenModelTests(unittest.TestCase):
    def test_backend_follows_the_lock_file(self):
        import importlib
        import sys
        with mock.patch.object(sys, "path", [str(ROOT / "tools" / "local"), *sys.path]):
            boot = importlib.import_module("_boot")
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "log.jsonl"
            options = dict(tool="t", seed=1, temperature=0.0, system_prompt="s", host=None, log_path=log, num_ctx=4096)
            with mock.patch.object(boot.LlamaServerChat, "verify", return_value=("d" * 64, "llama.cpp b1")) as verify:
                chat, meta = boot.open_model("unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M", gguf=Path("x.gguf"), **options)
            self.assertIsInstance(chat, boot.LlamaServerChat)
            self.assertEqual((meta["runtime"], meta["num_ctx"], verify.call_count), ("llama.cpp b1", 4096, 1))
            with mock.patch.object(boot, "OllamaChat") as ollama, mock.patch.object(boot, "pinned_digest", return_value="e"):
                ollama.return_value.version.return_value = "0.1"
                ollama.return_value.num_ctx = 4096
                _, meta = boot.open_model("llama3.1:8b", **options)
            self.assertEqual((meta["runtime"], meta["model_digest"]), ("ollama 0.1", "e"))
            self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 2)


if __name__ == "__main__":
    unittest.main()
