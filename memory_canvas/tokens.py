from __future__ import annotations

import json
import math


class TokenCounter:
    def __init__(self, model: str | None = None, local_only: bool = True):
        self.encoder = None
        self.label = "estimated_utf8_bytes_div4"
        if model:
            try:
                from transformers import AutoTokenizer
            except ImportError as exc:
                raise RuntimeError("Install the tokenizer extra for exact text token counting") from exc
            self.encoder = AutoTokenizer.from_pretrained(model, local_files_only=local_only)
            self.label = f"tokenizer:{model}"

    def count(self, text: str) -> int:
        if self.encoder is not None:
            return len(self.encoder.encode(text, add_special_tokens=False))
        return max(1, math.ceil(len(text.encode("utf-8")) / 4)) if text else 0

    def messages(self, messages: list, tools: list | None = None) -> int:
        # Chat-template overhead is deliberately labelled estimated, even with exact text tokens.
        return self.count(json.dumps({"messages": messages, "tools": tools or []}, ensure_ascii=False)) + 16


def pack_blocks(blocks: list[tuple[str, str]], budget: int, counter: TokenCounter) -> tuple[str, list[str], int]:
    """Include whole records only; never chop a version/status off a record."""
    selected, ids = [], []
    for record_id, text in blocks:
        proposed = "\n\n".join([*selected, text])
        if counter.count(proposed) <= budget:
            selected.append(text)
            ids.append(record_id)
    return "\n\n".join(selected), ids, len(blocks) - len(ids)
